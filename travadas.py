"""Detector de travadas: anota o que o PC fazia quando ele engasgou, congelou ou desligou, no jogo e fora dele.

- Fora de jogo (_watch_desktop) não há quadros para medir. Dois sinais: o próprio monitor ficou sem rodar (o PC inteiro
  parou) ou a janela da frente não respondeu (o programa travou).
- Quadros do jogo pelo PresentMon (Intel, MIT; ETW, sem injetar nada no jogo). Precisa de administrador.
- Uma leitura por segundo dos contadores do Windows (PDH próprio: o do memwatch mede média desde a última leitura).
- A lista de processos só a cada 5 s e no pico, para o monitor não virar a causa.
- "Caixa-preta" gravada no disco a cada 5 s: se o PC travar de vez, a próxima abertura lê o que acontecia antes.
- A causa é sempre "provável" e vem com os números; sem sinal nenhum, diz que não deu para saber.
"""
import collections
import ctypes
import json
import os
import re
import statistics
import struct
import subprocess
import sys
import threading
import time
import traceback
from ctypes import wintypes
from datetime import datetime, timezone

import psutil

import backend as bk
import bugreport
import mem
import memwatch
import paths

NO_WINDOW = 0x08000000
NORMAL_PRIORITY = 0x00000020
MB = 1024 * 1024

HITCH_MS = 50            # quadro mais lento que isso (e que 3x o normal do jogo) conta como engasgo
FREEZE_MS = 1000         # acima disso é congelamento
GRACE = 20               # s ignorados (só engasgos) no começo do jogo e ao voltar para ele: carregamento
MERGE = 6                # s: momentos mais próximos que isso viram um registro só
BOX_EVERY = 5
BOX_KEEP = 24            # 24 x 5 s = últimos 2 minutos na caixa-preta
KEEP_EVENTS = 200
KEEP_DAYS = 14

# fora de jogo
TICK = 0.25              # s entre olhadas
STALL = 1.0              # s a mais que o esperado sem o monitor rodar = o PC parou
PING_MS = 1200           # a janela da frente não responde nisso = programa travado
ACTIVE = 300             # s: sem mexer no PC há mais que isso, não conta (ninguém viu, ou é o Windows dormindo)
HEAT_SECS, HEAT_CPU, HEAT_GPU = 300, 90, 85      # calor só conta pela média de 5 minutos
MATCH_AFTER = 35         # s: espera o Windows gravar o que aconteceu antes de cruzar
AWAY = "Fora do jogo"

COUNTERS = {
    "cpu": r"\Processor Information(_Total)\% Processor Time",
    "perf": r"\Processor Information(_Total)\% Processor Performance",
    "disk_ms": r"\PhysicalDisk(_Total)\Avg. Disk sec/Transfer",
    "disk_queue": r"\PhysicalDisk(_Total)\Current Disk Queue Length",
    "pages_in": r"\Memory\Pages Input/sec",
    "commit": r"\Memory\% Committed Bytes In Use",
    "free": r"\Memory\Free & Zero Page List Bytes",
    "standby": r"\Memory\Standby Cache Normal Priority Bytes",
    "standby_low": r"\Memory\Standby Cache Reserve Bytes",
}


class _Counters(memwatch.Counters):
    """Mesma leitura PDH do memwatch, com a lista de contadores deste módulo."""

    def __init__(self):
        self._lock = threading.Lock()
        self._q, self._c, self._last = None, {}, {}
        try:
            self._pdh = ctypes.WinDLL("pdh")
            q = ctypes.c_void_p()
            if self._pdh.PdhOpenQueryW(None, None, ctypes.byref(q)) != 0:
                return
            self._q = q
            for key, path in COUNTERS.items():
                h = ctypes.c_void_p()
                if self._pdh.PdhAddEnglishCounterW(q, ctypes.c_wchar_p(path), None, ctypes.byref(h)) == 0:
                    self._c[key] = h
            self._pdh.PdhCollectQueryData(q)
        except (OSError, AttributeError):
            self._q = None

    def close(self):
        if self._q is not None:
            self._pdh.PdhCloseQuery(self._q)
            self._q = None


class _Cores:
    """DPC + interrupções do núcleo mais preso. A média dos núcleos esconde o caso comum: um driver segurando um só."""

    def __init__(self):
        self._q, self._c = None, []
        try:
            import win32pdh
            self._pdh = win32pdh
            self._q = win32pdh.OpenQuery()
            self._c = [win32pdh.AddEnglishCounter(self._q, rf"\Processor Information(*)\% {n} Time") for n in ("DPC", "Interrupt")]
            win32pdh.CollectQueryData(self._q)
        except Exception:
            self._q = None

    def read(self):
        if self._q is None:
            return None
        try:
            self._pdh.CollectQueryData(self._q)
            total = collections.Counter()
            for c in self._c:
                for core, v in self._pdh.GetFormattedCounterArray(c, self._pdh.PDH_FMT_DOUBLE).items():
                    if "_Total" not in core:
                        total[core] += v
            return round(max(total.values(), default=0), 1)
        except Exception:
            return None

    def close(self):
        if self._q is not None:
            self._pdh.CloseQuery(self._q)
            self._q = None


# ------------------------------------------------------------------ quadros
def presentmon_path():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    p = os.path.join(base, "presentmon", "PresentMon.exe")
    return p if os.path.isfile(p) else None


class FrameReader:
    """Lê os quadros do jogo. `spikes` recebe (hora, ms, ms_cpu, ms_gpu) de cada quadro lento."""

    def __init__(self):
        self.spikes = collections.deque(maxlen=500)
        self.normal = 16.7
        self.frames = 0
        self._p = None

    def start(self, pid):
        exe = presentmon_path()
        if not exe:
            return False
        try:
            self._p = subprocess.Popen(
                [exe, "--process_id", str(pid), "--output_stdout", "--no_console_stats", "--stop_existing_session",
                 "--session_name", "WebDarkTravadas", "--terminate_on_proc_exit"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace",
                creationflags=NO_WINDOW | NORMAL_PRIORITY)   # sem herdar prioridade baixa do WebDark
        except OSError:
            return False
        threading.Thread(target=self._read, args=(self._p,), daemon=True, name="travadas-quadros").start()
        return True

    def _read(self, p):
        head = None
        recent = collections.deque(maxlen=300)
        try:
            for line in p.stdout:
                row = line.rstrip("\r\n").split(",")
                if head is None:
                    if "Application" in row:
                        head = {name: i for i, name in enumerate(row)}
                    continue
                self.feed(head, row, recent)
        except (OSError, ValueError):
            pass

    def feed(self, head, row, recent):
        def num(*names):
            for n in names:
                i = head.get(n)
                if i is not None and i < len(row):
                    try:
                        return float(row[i])
                    except ValueError:
                        return None
            return None

        ms = num("FrameTime", "MsBetweenAppStart", "MsBetweenPresents")
        if ms is None:
            return
        self.frames += 1
        if len(recent) >= 60 and self.frames % 60 == 0:
            self.normal = statistics.median(recent)
        if len(recent) >= 60 and ms >= HITCH_MS and ms >= 3 * self.normal:
            self.spikes.append((time.time(), ms, num("CPUBusy", "MsCPUBusy"), num("GPUBusy", "MsGPUBusy")))
        else:
            recent.append(ms)

    def take(self):
        out = []
        while self.spikes:
            out.append(self.spikes.popleft())
        return out

    def alive(self):
        return self._p is not None and self._p.poll() is None

    def stop(self):
        p, self._p = self._p, None
        if p and p.poll() is None:
            try:
                p.kill()
                p.wait(3)
            except (OSError, subprocess.SubprocessError):
                pass
            # matar o processo não encerra a sessão ETW: encerra para não ficar gravando sozinha
            try:
                subprocess.run(["logman", "stop", "WebDarkTravadas", "-ets"], capture_output=True, timeout=10,
                               creationflags=NO_WINDOW)
            except (OSError, subprocess.SubprocessError):
                pass


# ------------------------------------------------------------------ processos
def snapshot():
    """{pid: (nome, segundos de CPU, bytes lidos+gravados, memória)} numa chamada só ao Windows
    (NtQuerySystemInformation). O psutil custava 350 ms de processador por lista: o monitor viraria a travada."""
    ntdll = ctypes.windll.ntdll
    size = 1 << 20
    while True:
        buf = ctypes.create_string_buffer(size)
        need = wintypes.ULONG()
        status = ntdll.NtQuerySystemInformation(5, buf, size, ctypes.byref(need)) & 0xFFFFFFFF
        if status != 0xC0000004:                  # STATUS_INFO_LENGTH_MISMATCH: a lista não coube
            break
        size = max(need.value + (1 << 17), size * 2)
    if status:
        return {}
    base, raw, off, out = ctypes.addressof(buf), buf.raw, 0, {}
    while True:                                   # SYSTEM_PROCESS_INFORMATION (Windows 64 bits)
        nxt = struct.unpack_from("<I", raw, off)[0]
        user, kernel = struct.unpack_from("<qq", raw, off + 40)
        length, ptr = struct.unpack_from("<H6xQ", raw, off + 56)
        pid = struct.unpack_from("<Q", raw, off + 80)[0]
        rss = struct.unpack_from("<Q", raw, off + 144)[0]
        read, write = struct.unpack_from("<qq", raw, off + 232)
        if pid not in (0, 4) and ptr and length:
            start = ptr - base
            out[pid] = (raw[start:start + length].decode("utf-16le", "replace"), (user + kernel) / 1e7, read + write, rss)
        if not nxt:
            return out
        off += nxt


def busiest(before, after, seconds, skip_pids=(), cpus=None):
    """Quem mais usou CPU, disco e RAM entre duas listas, somando os processos de cada programa."""
    cpus = cpus or psutil.cpu_count() or 1
    seconds = max(seconds, 0.5)
    by = collections.defaultdict(lambda: [0.0, 0.0, 0])
    for pid, (name, cpu, io, rss) in after.items():
        if pid in skip_pids:
            continue
        old = before.get(pid)
        e = by[name]
        if old and old[0] == name:
            e[0] += max(cpu - old[1], 0) * 100 / seconds / cpus
            e[1] += max(io - old[2], 0) / MB / seconds
        e[2] += rss

    def top(i, floor, digits):
        rows = sorted(by.items(), key=lambda kv: -kv[1][i])
        return [[k, round(v[i], digits)] for k, v in rows[:3] if v[i] >= floor]

    return {"cpu": top(0, 3, 1), "io": top(1, 5, 1), "ram": [[k, round(v[2] / MB)] for k, v in
                                                            sorted(by.items(), key=lambda kv: -kv[1][2])[:3]]}


# ------------------------------------------------------------------ eventos do Windows
_PROVIDERS = {
    ("Display", "4101"): "gpu_reset", ("nvlddmkm", "153"): "gpu_reset", ("amdkmdag", "4101"): "gpu_reset",
    ("disk", "153"): "disco", ("disk", "51"): "disco", ("stornvme", "129"): "disco", ("storahci", "129"): "disco",
    ("Microsoft-Windows-WHEA-Logger", "17"): "hardware", ("Microsoft-Windows-WHEA-Logger", "18"): "hardware",
    ("Microsoft-Windows-WHEA-Logger", "19"): "hardware",
    ("Microsoft-Windows-Resource-Exhaustion-Detector", "2004"): "sem_memoria",
    ("Microsoft-Windows-Kernel-Power", "41"): "desligou",
}


def _fixed_disks():
    """Números dos discos internos (os que têm uma letra fixa). Leitor de cartão e pendrive dão erro de disco à toa."""
    k32 = ctypes.windll.kernel32
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                                    wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    out = set()
    for letter in bk.fixed_drives():
        h = k32.CreateFileW("\\\\.\\" + letter[:2], 0, 3, None, 3, 0, None)
        if h in (None, wintypes.HANDLE(-1).value):
            continue
        info = (wintypes.DWORD * 3)()              # STORAGE_DEVICE_NUMBER
        got = wintypes.DWORD()
        if k32.DeviceIoControl(h, 0x2D1080, None, 0, info, ctypes.sizeof(info), ctypes.byref(got), None):
            out.add(info[1])
        k32.CloseHandle(h)
    return out


def parse_events(xml, disks=None):
    """XML do wevtutil -> [(hora, tipo)] só do que interessa aqui. `disks`: números dos discos internos."""
    out = []
    for e in xml.split("</Event>"):
        p = re.search(r"Provider Name=['\"]([^'\"]+)", e)
        i = re.search(r"<EventID[^>]*>(\d+)<", e)
        t = re.search(r"SystemTime=['\"]([^'\"]{19})", e)
        if not (p and i and t):
            continue
        kind = _PROVIDERS.get((p[1], i[1]))
        number = re.search(r"Harddisk(\d+)", e)
        if kind == "disco" and disks and number and int(number[1]) not in disks:
            continue
        if kind:
            when = datetime.strptime(t[1], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            out.append((when.timestamp(), kind))
    return out


def windows_events(since):
    ms = int(max(time.time() - since, 0) * 1000) + 60000
    ids = " or ".join(f"EventID={i}" for i in sorted({i for _, i in _PROVIDERS}))
    query = f"*[System[({ids}) and TimeCreated[timediff(@SystemTime) <= {ms}]]]"
    try:
        r = subprocess.run(["wevtutil", "qe", "System", f"/q:{query}", "/c:200", "/rd:true", "/f:xml"],
                           capture_output=True, timeout=20, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_events(r.stdout.decode("utf-8", "replace"), _fixed_disks())


# ------------------------------------------------------------------ veredito
def heavy_paging(s):
    """Muita página vindo do disco com RAM sobrando."""
    avail, total = s.get("avail_mb") or 0, s.get("total_mb") or 0
    return bool(total and avail > total * 0.2 and (s.get("pages_in") or 0) >= 2000
                and ((s.get("disk_queue") or 0) >= 8 or (s.get("disk_ms") or 0) >= 100))


def purged(before, after):
    """A memória foi esvaziada entre duas leituras: o cache em espera despencou e a livre subiu junto."""
    a, b = before.get("standby_mb"), after.get("standby_mb")
    fa, fb = before.get("free_mb"), after.get("free_mb")
    if None in (a, b, fa, fb):
        return False
    return a - b >= max(800, a * 0.5) and fb - fa >= 800


def refill(s):
    """Memória esvaziada (RAMMap, limpadores) voltando do disco. Sem os contadores novos (registro antigo), vale a
    leitura pesada sozinha; com eles, só se a limpeza foi vista: jogo carregando também lê muito do disco."""
    return heavy_paging(s) and ("standby_mb" not in s or bool(s.get("purged")))


def verdict(sample, busy=None, windows=(), frame=None):
    """(causa, detalhe). `sample` é a pior leitura em volta do momento."""
    s, busy = sample or {}, busy or {}
    top_ram = (busy.get("ram") or [["?", 0]])[0]
    if "gpu_reset" in windows:
        return "Driver de vídeo reiniciou", "o Windows registrou o reinício do driver"
    if "hardware" in windows:
        return "Erro de hardware", "o Windows registrou um erro de hardware (WHEA)"
    if "disco" not in windows and refill(s):
        return ("Programas trazendo a memória de volta do disco",
                f"{round(s['pages_in'])} páginas por segundo lidas do disco, com {s.get('avail_mb')} MB de RAM livres. "
                "Costuma acontecer depois de esvaziar a memória")
    if "disco" not in windows and heavy_paging(s):
        return ("O disco ficou ocupado trazendo dados para a memória",
                f"{round(s['pages_in'])} páginas por segundo lidas do disco, com {s.get('avail_mb')} MB de RAM livres")
    if "disco" in windows or (s.get("disk_ms") or 0) >= 100:
        io = busy.get("io") or []
        who = f"; quem mais usava o disco: {io[0][0]} ({io[0][1]} MB/s)" if io else ""
        return "Disco demorou a responder", f"resposta de {round(s.get('disk_ms') or 0)} ms{who}"
    avail, total = s.get("avail_mb"), s.get("total_mb")
    low = avail is not None and total and avail < max(500, total * 0.05)
    paging = (s.get("pages_in") or 0) >= 1000 and avail is not None and total and avail < total * 0.10
    if "sem_memoria" in windows or low or paging or (s.get("commit") or 0) >= 95:
        return "Faltou memória RAM", f"{avail} MB livres; quem mais ocupava: {top_ram[0]} ({top_ram[1]} MB)"
    if (s.get("drivers") or 0) >= 20:
        return "Um driver segurou o processador", f"{round(s['drivers'])}% de um núcleo em DPC e interrupções (rede, áudio, vídeo ou USB)"
    hot = (s.get("cpu_temp") or 0) >= 92 or (s.get("gpu_temp") or 0) >= 86
    slow = (s.get("perf") or 100) < 70 and (s.get("cpu") or 0) >= 70
    if hot or slow:
        temps = f"CPU {s.get('cpu_temp', '?')} °C, GPU {s.get('gpu_temp', '?')} °C"
        return "Esquentou e reduziu o clock" if hot else "Processador reduziu o clock", f"{temps}; {round(s.get('perf') or 0)}% do clock"
    cpu = busy.get("cpu") or []
    if cpu and cpu[0][1] >= 15:
        return f"{cpu[0][0]} disputou o processador", f"usou {cpu[0][1]}% do processador"
    io = busy.get("io") or []
    if io and io[0][1] >= 50:
        return f"{io[0][0]} usou muito o disco", f"{io[0][1]} MB/s"
    if (s.get("cpu") or 0) >= 92:
        return "Processador no limite", f"{round(s['cpu'])}% de uso"
    if frame:
        ms, cpu_ms, gpu_ms = frame
        if gpu_ms is not None and gpu_ms >= ms * 0.8:
            return "Placa de vídeo no limite", f"o quadro levou {round(ms)} ms e a placa trabalhou {round(gpu_ms)} ms"
        if cpu_ms is not None and cpu_ms >= ms * 0.8:
            return "O próprio jogo demorou no processador", f"{round(cpu_ms)} ms de processador no quadro (carregamento ou shaders)"
    return "Não deu para saber", "nenhum dos sinais medidos saiu do normal"


def _saw_rammap(sample, procs):
    """RAMMap aberto na hora da travada com leitura pesada: conta como limpeza mesmo sem ver a queda."""
    if any(v[0].lower().startswith("rammap") for v in procs.values()):
        sample["purged"] = 1


def judge(event, windows=()):
    """Causa e detalhe de um momento. `what` e `app` só existem fora de jogo."""
    cause, detail = verdict(event["sample"], event["busy"], windows, event["frame"])
    if event.get("what"):
        if cause == "Não deu para saber":
            detail = "nada mais saiu do normal"
            if event.get("app"):
                cause = f"{event['app']} parou de responder"
        detail = f"{event['what']}; {detail}"
    return cause, detail


def worst(samples):
    """Junta leituras num "pior caso": maior de tudo, menor RAM livre e menor clock."""
    out = {}
    for s in samples:
        for k, v in s.items():
            if v is None or k == "t":
                continue
            out[k] = v if k not in out else (min if k in ("avail_mb", "perf") else max)(out[k], v)
    return out


# ------------------------------------------------------------------ o detector
class Detector:
    GRACE = GRACE

    def __init__(self, game_fn=lambda: None, on_fn=lambda: True, temp_fn=lambda: None, admin_fn=lambda: False):
        self._game_fn, self._on_fn, self._temp_fn, self._admin_fn = game_fn, on_fn, temp_fn, admin_fn
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self._events = _load("travadas.json", [])
        for e in self._events:       # registros de antes desta regra
            if e.get("sample") and refill(e["sample"]):
                e.setdefault("busy", {}), e.setdefault("frame", None)
                e["cause"], e["detail"] = judge(e)
        self._last_mem, self._purged_at = None, 0.0
        self._temps = collections.deque()       # (hora, cpu, gpu) dos últimos 5 minutos
        self._heat = _load("calor.json", {})
        self.running = None          # nome do jogo sendo vigiado
        self.frames_on = False
        self.desktop = False         # vigiando fora de jogo

    # ---- ciclo
    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True, name="travadas")
            self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(5)

    def _loop(self):
        try:
            self._recover()
        except Exception:
            bugreport.log(traceback.format_exc())
        while not self._stop.wait(3):
            try:
                if not self._on_fn():
                    continue
                g = self._game()
                if g:
                    self._watch(g)
                else:
                    self._watch_desktop()
            except Exception:
                bugreport.log(traceback.format_exc())
                self._stop.wait(30)

    def _game(self):
        """O jogo do Modo game; sem ele, o programa da frente se estiver numa pasta de jogos."""
        try:
            g = self._game_fn()
            if g and g.get("pid"):
                return {"pid": g["pid"], "name": g.get("name") or g.get("exe")}
        except Exception:
            pass
        try:
            p = psutil.Process(mem._foreground_pid())
            name = p.name().lower()
            if name not in mem.NOT_GAMES and any(gp in p.exe().lower() for gp in mem.GAME_PATHS):
                return {"pid": p.pid, "name": p.name()}
        except (psutil.Error, OSError):
            pass
        return None

    def _sample(self, counters, cores, temps):
        c = counters.read()
        vm = psutil.virtual_memory()
        s = {"t": round(time.time(), 1), "avail_mb": vm.available // MB, "total_mb": vm.total // MB}
        for k in ("cpu", "perf", "pages_in", "commit", "disk_queue"):
            if k in c:
                s[k] = round(c[k], 1)
        if "disk_ms" in c:
            s["disk_ms"] = round(c["disk_ms"] * 1000, 1)
        if "free" in c and "standby" in c:
            s["free_mb"] = int(c["free"] // MB)
            s["standby_mb"] = int((c["standby"] + c.get("standby_low", 0)) // MB)
            if self._last_mem and purged(self._last_mem, s):
                self._purged_at = s["t"]
            self._last_mem = s
            if s["t"] - self._purged_at <= 120:
                s["purged"] = 1
        drivers = cores.read()
        if drivers is not None:
            s["drivers"] = drivers
        if temps:
            s["cpu_temp"], s["gpu_temp"] = temps.get("cpu"), temps.get("gpu")
        return s

    def _watch_desktop(self):
        """Fora de jogo, até abrir um jogo ou o monitor ser desligado."""
        counters, cores = _Counters(), _Cores()
        samples = collections.deque(maxlen=10)
        box = collections.deque(maxlen=BOX_KEEP)
        pending, temps, hang = [], None, None
        procs, procs_t = snapshot(), time.time()
        last, tick = _awake(), 0
        _above_normal()                                  # o monitor não pode ser o último a ganhar o processador
        self.desktop = True
        try:
            while not self._stop.wait(TICK) and self._on_fn():
                now, clock = time.time(), _awake()
                gap, last = clock - last - TICK, clock
                tick += 1
                if tick % 12 == 0 and self._game():
                    break
                if tick % 20 == 1:
                    try:
                        temps = self._read_temps()
                    except Exception:
                        temps = None
                stall = STALL <= gap < 120 and _idle() < ACTIVE
                if tick % 4 == 1 or stall:
                    samples.append(self._sample(counters, cores, temps))
                found = None                             # (segundos, o que houve, programa)
                if stall:
                    found = (gap, f"o PC inteiro parou por {_secs(gap)}", None)
                else:
                    before = _awake()
                    stuck = _stuck_app()
                    last += _awake() - before            # a espera pela resposta não conta como PC parado
                    if stuck and _idle() < ACTIVE:
                        hang = hang or [before, stuck, False]
                        if not hang[2] and _awake() - hang[0] >= 20:          # travado de vez: anota sem esperar voltar
                            hang[2] = True
                            found = (_awake() - hang[0], f"{stuck} está sem responder há mais de 20 s", stuck)
                    elif hang:
                        secs = before - hang[0]
                        if not hang[2]:
                            found = (secs, f"{hang[1]} parou de responder por {_secs(secs)}", hang[1])
                        hang = None
                if found:
                    secs, what, app = found
                    now = time.time()
                    now_procs = snapshot()
                    busy = busiest(procs, now_procs, max(now - procs_t, 1.0), skip_pids={os.getpid()})
                    near = worst(list(samples)[-4:])
                    _saw_rammap(near, now_procs)
                    front = app or _front_name()
                    event = {"t": now, "game": f"{AWAY}, com {front} na frente" if front else AWAY, "kind": "congelou",
                             "ms": round(secs * 1000), "count": 1, "what": what, "app": app, "sample": near, "busy": busy,
                             "frame": None}
                    event["cause"], event["detail"] = judge(event)
                    if pending and now - pending[-1]["t"] <= MERGE:
                        self._merge(pending[-1], event)
                    else:
                        pending.append(event)
                        self._add(event)
                    last = _awake()
                if pending and now - pending[-1]["t"] >= MATCH_AFTER:
                    self._match_windows(pending, pending[0]["t"] - 60)
                    pending = []
                    last = _awake()
                if tick % 20 == 0:                       # a cada 5 s: nova base dos programas
                    now_procs = snapshot()
                    busy = busiest(procs, now_procs, now - procs_t, skip_pids={os.getpid()})
                    procs, procs_t = now_procs, now
                    if tick % 40 == 0:                   # caixa-preta a cada 10 s: se travar de vez, fica o que havia antes
                        box.append({**worst(list(samples)[-10:]), "t": now, "busy": busy})
                        _save("travadas_caixa.json", {"game": AWAY, "open": True, "rows": list(box)}, sync=True)
        finally:
            counters.close()
            cores.close()
            self.desktop = False
            _save("travadas_caixa.json", {"game": AWAY, "open": False, "rows": []})
            if pending:
                self._match_windows(pending, pending[0]["t"] - 60)

    def _watch(self, game):
        pid, name = game["pid"], game["name"]
        try:
            proc = psutil.Process(pid)
        except psutil.NoSuchProcess:         # fechou entre a leitura do Modo game e agora
            return
        counters, cores, reader = _Counters(), _Cores(), FrameReader()
        self.running = name
        self.frames_on = bool(self._admin_fn()) and reader.start(pid)
        samples = collections.deque(maxlen=10)
        box = collections.deque(maxlen=BOX_KEEP)
        session, start = [], time.time()
        temps, procs, procs_t = None, snapshot(), time.time()
        front, hung, tick, last = False, False, 0, time.time()
        since = time.time()                  # quando o jogo ganhou o foco
        try:
            while not self._stop.wait(1) and proc.is_running() and self._on_fn():
                now = time.time()
                gap, last = now - last, now
                tick += 1
                if tick % 5 == 1:
                    try:
                        temps = self._read_temps()
                    except Exception:
                        temps = None
                s = self._sample(counters, cores, temps)
                samples.append(s)
                was_front, front = front, mem._foreground_pid() == pid
                if front and not was_front:
                    since = now
                spikes = reader.take()
                is_hung = _is_hung()
                kind = frame = None
                stalled = max((x[1] for x in spikes), default=0)
                if front and was_front and spikes and (now - since >= self.GRACE or stalled >= FREEZE_MS):   # fora de foco o jogo cai de FPS de propósito
                    t, ms, cpu_ms, gpu_ms = max(spikes, key=lambda x: x[1])
                    kind = "congelou" if ms >= FREEZE_MS else "engasgo"
                    frame, dur, count = (ms, cpu_ms, gpu_ms), ms, len(spikes)
                if is_hung and not hung and front:
                    kind, dur, count = "congelou", 5000, 1
                elif 3 <= gap < 120 and was_front and (not self.frames_on or stalled >= gap * 500):
                    # nem este programa rodou. Com os quadros ligados, o jogo tem que ter parado junto; 2 min+ é suspensão
                    kind, dur, count = "congelou", gap * 1000, 1
                hung = is_hung
                if kind:
                    now_procs = snapshot()
                    busy = busiest(procs, now_procs, now - procs_t, skip_pids={pid, os.getpid()})
                    near = worst(list(samples)[-4:])
                    _saw_rammap(near, now_procs)
                    cause, detail = verdict(near, busy, frame=frame)
                    event = {"t": now, "game": name, "kind": kind, "ms": round(dur), "count": count, "cause": cause,
                             "detail": detail, "sample": near, "busy": busy, "frame": frame}
                    if session and now - session[-1]["t"] <= MERGE:
                        self._merge(session[-1], event)
                    else:
                        session.append(event)
                        self._add(event)
                if tick % BOX_EVERY == 0:
                    now_procs = snapshot()
                    box.append({**worst(list(samples)[-BOX_EVERY:]), "t": now,
                                "busy": busiest(procs, now_procs, now - procs_t, skip_pids={pid, os.getpid()})})
                    procs, procs_t = now_procs, now
                    _save("travadas_caixa.json", {"game": name, "open": True, "rows": list(box)}, sync=True)
        finally:
            reader.stop()
            counters.close()
            cores.close()
            self.running, self.frames_on = None, False
            _save("travadas_caixa.json", {"game": name, "open": False, "rows": []})
            if session:
                self._match_windows(session, start)

    def _match_windows(self, session, since):
        """Cruza com o que o Windows registrou (driver de vídeo, disco, hardware) até 30 s em volta de cada momento."""
        found = windows_events(since)
        if not found:
            return
        with self._lock:
            for e in session:
                kinds = {k for t, k in found if abs(t - e["t"]) <= 30 and k != "desligou"}
                if kinds:
                    e["cause"], e["detail"] = judge(e, kinds)
            _save("travadas.json", self._events)

    def _recover(self):
        """A caixa-preta ficou aberta: o WebDark não fechou direito. Só vira registro se o Windows confirmar o desligamento."""
        box = _load("travadas_caixa.json", {})
        if not isinstance(box, dict) or not box.get("open") or not box.get("rows"):
            return
        rows = box["rows"]
        end = rows[-1].get("t", 0)
        found = windows_events(end - 120)
        boot = psutil.boot_time()
        if boot > end and any(k == "desligou" and t > end for t, k in found):     # o 41 é gravado no boot seguinte, por isso só o "depois"
            last = rows[-6:]
            busy = last[-1].get("busy") or {}
            near = worst([{k: v for k, v in r.items() if k != "busy"} for r in last])
            kinds = {k for t, k in found if end - 120 <= t <= boot + 120 and k != "desligou"}
            cause, detail = verdict(near, busy, kinds)
            self._add({"t": end, "game": box.get("game"), "kind": "desligou", "ms": 0, "count": 1, "cause": cause,
                       "detail": detail, "sample": near, "busy": busy, "frame": None})
        _save("travadas_caixa.json", {"open": False, "rows": []})

    # ---- calor
    def _read_temps(self):
        """Lê a temperatura e anota quando a MÉDIA de 5 minutos passa do limite (um pico solto não conta)."""
        t = self._temp_fn()
        if t:
            self._note_temp(time.time(), t.get("cpu"), t.get("gpu"))
        return t

    def _note_temp(self, now, cpu, gpu):
        q = self._temps
        if q and now - q[-1][0] > 60:          # ficou sem ler (suspensão, monitor desligado): recomeça
            q.clear()
        q.append((now, cpu, gpu))
        while now - q[0][0] > HEAT_SECS:
            q.popleft()
        if now - q[0][0] < HEAT_SECS * 0.9:
            return
        avg = {}
        for k, i, limit in (("cpu", 1, HEAT_CPU), ("gpu", 2, HEAT_GPU)):
            v = [x[i] for x in q if x[i] is not None]
            if v and sum(v) / len(v) >= limit:
                avg[k] = round(sum(v) / len(v))
        if avg:
            save = now - self._heat.get("t", 0) >= 60
            self._heat = dict(avg, t=now)
            if save:
                _save("calor.json", self._heat)

    def heat(self):
        """{"cpu"|"gpu": média, "t": quando} da última vez que ficou quente por 5 minutos, ou {}."""
        return dict(self._heat)

    # ---- leitura
    def _add(self, event):
        with self._lock:
            cut = time.time() - KEEP_DAYS * 86400
            self._events = [e for e in self._events if e.get("t", 0) >= cut][-(KEEP_EVENTS - 1):] + [event]
            _save("travadas.json", self._events)

    def _merge(self, old, new):
        """Uma sequência (tela de carregamento, troca de partida) é um momento só, com o pior de cada coisa."""
        with self._lock:
            old["t"], old["count"] = new["t"], old["count"] + new["count"]
            if "congelou" in (old["kind"], new["kind"]):
                old["kind"] = "congelou"
            if new["ms"] >= old["ms"]:
                old["ms"], old["frame"], old["busy"] = new["ms"], new["frame"], new["busy"]
                for k in ("game", "what", "app"):
                    if k in new:
                        old[k] = new[k]
            old["sample"] = worst([old["sample"], new["sample"]])
            old["cause"], old["detail"] = judge(old)
            _save("travadas.json", self._events)

    def report(self):
        with self._lock:
            events = [{k: e.get(k) for k in ("t", "game", "kind", "ms", "count", "cause", "detail")} for e in self._events]
        return {"running": self.running, "desktop": self.desktop, "frames": self.frames_on, "events": events[::-1]}

    def find(self, t):
        with self._lock:
            return next((dict(e) for e in self._events if e.get("t") == t), None)

    def clear(self):
        with self._lock:
            self._events = []
            _save("travadas.json", self._events)


def _awake():
    """Segundos em que o PC esteve acordado (suspensão e hibernação não contam)."""
    n = ctypes.c_ulonglong()
    ctypes.windll.kernel32.QueryUnbiasedInterruptTime(ctypes.byref(n))
    return n.value / 1e7


def _secs(s):
    return f"{s:.1f} s".replace(".", ",")


def _above_normal():
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentThread.restype = wintypes.HANDLE
    k32.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]
    k32.SetThreadPriority(k32.GetCurrentThread(), 1)


def _idle():
    """Segundos desde a última tecla ou movimento de mouse."""
    class _Last(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
    info = _Last(ctypes.sizeof(_Last), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000


def _front():
    """(janela, pid) da frente, ou (None, 0)."""
    u32 = ctypes.WinDLL("user32")
    u32.GetForegroundWindow.restype = wintypes.HWND
    u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    hwnd = u32.GetForegroundWindow()
    pid = wintypes.DWORD()
    if hwnd:
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return hwnd, pid.value


def _name(pid):
    try:
        return psutil.Process(pid).name()
    except (psutil.Error, ValueError):
        return ""


def _front_name():
    pid = _front()[1]
    return _name(pid) if pid and pid != os.getpid() else ""


def _answers(hwnd, ms=PING_MS):
    """A janela responde dentro de `ms`? (mensagem vazia: não muda nada no programa)"""
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    u32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, wintypes.UINT,
                                        wintypes.UINT, ctypes.c_void_p]
    u32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    u32.IsHungAppWindow.argtypes = [wintypes.HWND]
    result = ctypes.c_size_t()
    start = _awake()
    if u32.SendMessageTimeoutW(hwnd, 0, 0, 0, 0x0002, ms, ctypes.byref(result)):       # WM_NULL, SMTO_ABORTIFHUNG
        return True
    # falha na hora sem estar travada = sem permissão (programa de administrador) ou janela que fechou
    return not (_awake() - start >= ms / 1000 * 0.8 or u32.IsHungAppWindow(hwnd))


def _stuck_app():
    """Nome do programa da frente se ele não está respondendo, senão None."""
    hwnd, pid = _front()
    if not hwnd or pid == os.getpid() or _answers(hwnd):
        return None
    return _name(pid) or "O programa da frente"


def _is_hung():
    u32 = ctypes.WinDLL("user32")        # próprio: mudar os tipos no ctypes.windll vale para o app todo
    u32.GetForegroundWindow.restype = wintypes.HWND
    u32.IsHungAppWindow.argtypes = [wintypes.HWND]
    return bool(u32.IsHungAppWindow(u32.GetForegroundWindow()))


def _load(name, default):
    try:
        with open(os.path.join(paths.data_dir(), name), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) else default
    except (OSError, ValueError):
        return default


def _save(name, data, sync=False):
    path = os.path.join(paths.data_dir(), name)
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f)
            if sync:                       # se o PC travar agora, o que já foi escrito tem que estar no disco
                f.flush()
                os.fsync(f.fileno())
        os.replace(path + ".tmp", path)
    except OSError:
        pass
