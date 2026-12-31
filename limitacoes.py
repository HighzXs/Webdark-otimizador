"""Aba Limitações (tela BIOS): o que está segurando o PC (processador, placa de vídeo, memória e disco), parado e com
carga. Só leitura.

Parado, o processador quase sempre aparece sem limite: os limites de energia e calor só aparecem com carga. Por isso há um
teste curto que ocupa todos os núcleos e acompanha clock, temperatura e o limite do Windows.
"""
import ctypes
import json
import os
import shutil
import subprocess
import threading

import psutil

import backend as bk
import bench
import coleta
import cpu
import gpu3d
import limite

WARMUP, SECONDS = 3, 12
HOT_PEAK = 95
GPU_HOT = 86
GPU_WARM = 75


def _row(title, value, status, desc=""):
    return {"title": title, "value": value, "status": status, "desc": desc}


def plan_rows(max_pct, boost, mhz, on_battery):
    """Cada argumento é o valor do plano de energia em uso, ou None se o PC não tem a opção."""
    rows = []
    if on_battery is not None:
        rows.append(_row("Energia", "Na bateria", "adjust", "Na bateria o notebook segura o processador e a placa de vídeo. "
                         "Ligue o carregador para jogar.") if on_battery else _row("Energia", "Na tomada", "ok"))
    if max_pct is not None:
        rows.append(_row("Processador máximo no plano de energia", f"{max_pct}%", "ok" if max_pct >= 100 else "adjust",
                         "" if max_pct >= 100 else "O plano de energia impede o processador de passar disso. "
                         "Ajuste em Sistema, Energia e clock."))
    if boost is not None:
        rows.append(_row("Turbo no plano de energia", "Desligado" if boost == 0 else "Ligado",
                         "adjust" if boost == 0 else "ok",
                         "Sem turbo o processador não passa do clock base." if boost == 0 else ""))
    if mhz:
        rows.append(_row("Limite de frequência no plano de energia", f"{mhz} MHz", "adjust",
                         "Alguém definiu um teto de clock. Ajuste em Sistema, Energia e clock."))
    return rows


def parse_gpu(line):
    """"16, 16, 50.00, 30.00, 900, 4096" (PCIe atual e máxima, potência padrão e em vigor, memória usada e total)."""
    num = []
    for raw in line.split(","):
        try:
            num.append(float(raw.strip()))
        except ValueError:
            num.append(None)                              # "[N/A]": o PC não informa
    if len(num) != 6:
        return []
    cur, top, default, now, used, total = num
    rows = []
    if cur and top:
        rows.append(_row("Ligação PCIe da placa de vídeo", f"x{cur:.0f} de x{top:.0f}", "ok" if cur >= top else "adjust",
                         "" if cur >= top else "A placa está usando menos linhas do que aceita. No desktop, confira se ela "
                         "está no slot de cima. Em notebook isso é do projeto e não dá para mudar."))
    if default and now:
        rows.append(_row("Potência da placa de vídeo", f"{now:.0f} W de {default:.0f} W", "info",
                         "Em notebook é normal a potência em vigor ficar abaixo do padrão: ela sobe e desce conforme o calor "
                         "e o uso." if now < default else ""))
    if used is not None and total:
        full = used / total >= 0.9
        rows.append(_row("Memória de vídeo em uso", f"{used / 1024:.1f} de {total / 1024:.1f} GB".replace(".", ","),
                         "adjust" if full else "ok",
                         "Quase cheia: o jogo engasga. Feche o que usa a placa ou baixe a qualidade das texturas." if full else ""))
    return rows


def gpu_rows():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return [_row("Placa de vídeo", "Sem leitura", "unknown", "Só consigo ler os limites de placas NVIDIA.")]
    fields = ("pcie.link.width.current,pcie.link.width.max,power.default_limit,enforced.power.limit,"
              "memory.used,memory.total")
    try:
        r = subprocess.run([exe, "--query-gpu=" + fields, "--format=csv,noheader,nounits"], capture_output=True,
                           text=True, timeout=8, creationflags=0x08000000)
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_gpu(r.stdout.strip().split("\n")[0]) if r.returncode == 0 else []


class _Perf(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong)] + [(n, ctypes.c_size_t) for n in (
        "commit", "commit_limit", "commit_peak", "phys", "avail", "cache", "kernel", "paged", "nonpaged", "page")] + [
        (n, ctypes.c_ulong) for n in ("handles", "processes", "threads")]


def commit_percent():
    """Memória prometida aos programas (RAM + arquivo de paginação), em % do máximo, ou None."""
    info = _Perf()
    info.cb = ctypes.sizeof(info)
    if not ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(info), info.cb) or not info.commit_limit:
        return None
    return info.commit * 100 / info.commit_limit


def ram_rows(modules, percent, commit):
    """modules: [{"speed", "conf"}] dos pentes; percent: RAM em uso; commit: commit_percent()."""
    rows = [_row("RAM em uso", f"{percent:.0f}%", "adjust" if percent >= 85 else "ok",
                 "Sobra pouca: o Windows passa a usar o disco e o PC engasga. Veja Sistema, Memória." if percent >= 85 else "")]
    if commit is not None and commit >= 85:
        rows.append(_row("Memória prometida aos programas", f"{commit:.0f}% do máximo", "adjust",
                         "Perto do máximo, programas fecham sozinhos. Feche alguns ou deixe o arquivo de paginação automático."))
    speeds = [(m.get("conf") or 0, m.get("speed") or 0) for m in modules]
    if speeds and all(c and s for c, s in speeds):
        conf, rated = min(c for c, _ in speeds), max(s for _, s in speeds)
        rows.append(_row("Velocidade da memória", f"{conf} de {rated} MT/s", "ok" if conf >= rated else "adjust",
                         "" if conf >= rated else "A memória roda abaixo do que os pentes aceitam. Veja o XMP/EXPO na aba "
                         "Passo a passo (notebook quase nunca tem essa opção)."))
    if modules:
        one = len(modules) == 1
        rows.append(_row("Canal da memória", "1 pente" if one else f"{len(modules)} pentes", "adjust" if one else "ok",
                         "Com um pente só, a memória anda pela metade. Dois pentes iguais dão mais FPS." if one else ""))
    return rows


def disk_rows(free, total, media):
    rows = []
    if total:
        low = free / total <= 0.2
        rows.append(_row("Espaço livre no disco do Windows", f"{free / 1024 ** 3:.0f} de {total / 1024 ** 3:.0f} GB",
                         "adjust" if low else "ok", "Disco muito cheio deixa o Windows lento. Veja a tela Limpeza." if low else ""))
    if media in ("SSD", "HDD"):
        rows.append(_row("Tipo do disco do Windows", media, "adjust" if media == "HDD" else "ok",
                         "HD é o que mais segura um PC no dia a dia. Trocar por um SSD muda tudo." if media == "HDD" else ""))
    return rows


def _parts():
    """Pentes de memória e tipo do disco do Windows (PowerShell, alguns segundos)."""
    script = (
        "$e='SilentlyContinue';"
        "$m=@(Get-CimInstance Win32_PhysicalMemory -EA $e|ForEach-Object{@{speed=[int]$_.Speed;conf=[int]$_.ConfiguredClockSpeed}});"
        "$n=(Get-Partition -DriveLetter C -EA $e|Get-Disk -EA $e).Number;"
        "$d=(Get-PhysicalDisk -EA $e|Where-Object{[string]$_.DeviceId -eq [string]$n}|Select-Object -First 1).MediaType;"
        "@{mem=$m;media=[string]$d}|ConvertTo-Json -Depth 3 -Compress")
    try:
        d = json.loads(bk.ps(script, timeout=30) or "{}")
    except (ValueError, OSError, subprocess.SubprocessError):
        return [], ""
    mem = d.get("mem") or []
    return (mem if isinstance(mem, list) else [mem]), d.get("media") or ""


def _group(name, rows):
    return [dict(r, group=name) for r in rows]


def read():
    """Os limites que dá para ver sem forçar o PC."""
    battery = psutil.sensors_battery()
    on_battery = None if battery is None else not battery.power_plugged
    column = 1 if on_battery else 0
    values = []
    for key in ("max", "boost", "freq"):
        try:
            v = cpu.read(key)
        except OSError:
            v = None
        values.append(v[column] if v else None)
    lim = limite.describe(limite.read())
    modules, media = _parts()
    try:
        use = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
        free, total = use.free, use.total
    except OSError:
        free, total = 0, 0
    return (_group("Processador e energia",
                   [_row("Windows segurando o processador", lim["value"], lim["status"], lim["desc"])]
                   + plan_rows(*values, on_battery))
            + _group("Placa de vídeo", gpu_rows())
            + _group("Memória", ram_rows(modules, psutil.virtual_memory().percent, commit_percent()))
            + _group("Disco", disk_rows(free, total, media)))


def gpu_verdict(samples):
    """samples: leituras de coleta.read_gpu() durante o teste 3D -> linha com o resultado."""
    busy = [s for s in samples if s.get("gpu_use", 0) >= 50]
    if not busy:
        return _row("Placa de vídeo com carga", "Não consegui medir", "unknown",
                    "Só leio placas NVIDIA, e o teste 3D precisa ter rodado nela.")
    temp = max((s.get("gpu_temp", 0) for s in busy), default=0)
    clocks = [s["gpu_mhz"] for s in busy if "gpu_mhz" in s]
    facts = f"Durante o teste: pico de {temp:.0f} °C"
    facts += f", clock médio {sum(clocks) / len(clocks):.0f} MHz. " if clocks else ". "
    share = lambda key: sum(1 for s in busy if s.get(key)) / len(busy)
    # O aviso "térmico por software" sozinho não prova calor: há driver de notebook que o acende junto com o limite de energia
    # (GTX 1650: aceso a 65 °C). Só conta se a temperatura confirmar.
    soft = share("gpu_soft_heat") >= 0.2 and temp >= GPU_WARM
    if share("gpu_hard_heat") or soft or temp >= GPU_HOT:
        return _row("Placa de vídeo com carga", "Limitada por calor", "adjust",
                    facts + "Limpe o cooler e as entradas de ar e, no notebook, use numa mesa dura.")
    if share("gpu_cap") >= 0.5:
        return _row("Placa de vídeo com carga", "No limite de energia", "info",
                    facts + "Em carga total isso é normal, principalmente em notebook.")
    return _row("Placa de vídeo com carga", "Não está limitando", "ok", facts)


def verdict(m, clock, base):
    """m: bench.measure(); clock e base em MHz (ou None). -> linha com o resultado do teste com carga."""
    ghz = lambda v: f"{v / 1000:.2f}".replace(".", ",") + " GHz"
    facts = []
    if clock:
        facts.append(f"clock médio {ghz(clock)}" + (f" (base {ghz(base)})" if base else ""))
    if m.get("peak") is not None:
        facts.append(f"pico de {m['peak']:.0f} °C")
    if m.get("limit") is not None:
        facts.append(f"limite do Windows {m['limit']:.0f}%")
    facts = ("Durante o teste: " + ", ".join(facts) + ". ") if facts else ""
    if m.get("hot") or (m.get("peak") or 0) >= HOT_PEAK:
        return _row("Processador com carga", "Limitado por calor", "adjust",
                    facts + "Limpe o cooler e as entradas de ar e, no notebook, use numa mesa dura.")
    if m.get("limit") is not None and m["limit"] < limite.NOW_PCT:
        return _row("Processador com carga", "O Windows segurou o processador", "adjust",
                    facts + "Pode ser calor ou energia: veja a temperatura, o plano de energia e o carregador.")
    if clock and base and clock < base * 0.95:
        return _row("Processador com carga", "Abaixo do clock base", "adjust",
                    facts + "Normalmente é o limite de energia do notebook ou da placa-mãe.")
    if clock is None and m.get("limit") is None:
        return _row("Processador com carga", "Sem leitura", "unknown", facts + "Este PC não informa o clock nem o limite.")
    return _row("Processador com carga", "Não está limitando", "ok", facts + "O processador aguentou a carga sem ser segurado.")


class Runner:
    def __init__(self, temp_fn):
        self._temp_fn = temp_fn
        self._cancel = threading.Event()
        self.running = False

    def cancel(self):
        self._cancel.set()

    def _gpu(self):
        samples, over = [], threading.Event()

        def sample():
            while not over.wait(1):
                s = coleta.read_gpu()
                if s:
                    samples.append(s)

        reader = threading.Thread(target=sample, daemon=True)
        reader.start()
        try:
            gpu3d.run()                                    # abre a janela do teste 3D (uns 8 s de carga)
        finally:
            over.set()
            reader.join(6)
        return gpu_verdict(samples)

    def start(self, done):
        """Roda o teste em segundo plano e chama done(linhas), vazio se foi cancelado."""
        if self.running:
            return
        self.running = True
        self._cancel.clear()

        def work():
            rows, clocks = [], []

            def sample():                                  # bench.measure chama uma vez por segundo
                try:
                    live = cpu.live()
                    if live:
                        clocks.append(live[0])
                except OSError:
                    pass
                return self._temp_fn()

            try:
                m = bench.measure(sample, self._cancel, warmup=WARMUP, seconds=SECONDS)
                if m is not None:
                    used = clocks[WARMUP:]
                    freq = psutil.cpu_freq()
                    rows.append(verdict(m, sum(used) / len(used) if used else None, freq.max if freq else None))
                    if not self._cancel.is_set():
                        rows.append(self._gpu())
            except Exception as e:
                rows.append(_row("Teste com carga", "O teste falhou", "unknown", str(e)[:200]))
            finally:
                self.running = False
                done(rows)

        threading.Thread(target=work, daemon=True, name="limitacoes").start()
