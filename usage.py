"""Uso do PC: observa em segundo plano (só se o usuário ligar) quanto cada programa fica em foco e quanta RAM/CPU gasta.

Guarda só o nome do .exe e números (segundos, MB, %, °C), nunca título de janela, em %APPDATA%\\FaxinaVarzea\\usage.json.
Temperatura: por dia (média e pico da CPU e da GPU, e só enquanto joga) em "temps", e por programa a média da CPU
enquanto ele estava aberto ("tc"/"tt"). Vem de `temp_fn` (thermal.QuickTemp).
Nada sai do PC. As recomendações em cima desses números ficam em recs.py.
"""
import paths
import ctypes
import json
import os
import threading
import time
from ctypes import wintypes

import psutil

import mem
import system

SAMPLE = 30.0              # segundos entre leituras
IDLE_LIMIT = 300.0         # sem teclado nem mouse por tanto tempo: o foco não conta (você saiu)
KEEP_DAYS = 30
SAVE_EVERY = 300.0
MIN_MB = 30                # programas menores que isso nem entram (a menos que estejam em foco)
VERSION = 1

# Nunca entram no histórico nem nas recomendações: antivírus, drivers de vídeo e áudio, anti-cheat, o próprio WebDark.
PROTECTED = set(system.PROTECTED_NAMES) | {"webdark.exe", "presentmon.exe", "steam.exe", "steamservice.exe"}
PROTECTED_PARTS = ("antivir", "defender", "avast", "avg", "avira", "kaspersky", "avp.exe", "avpui", "mbam", "malwarebytes", "norton",
                   "mcafee", "egui.exe", "ekrn", "bdagent", "bitdefender", "sophos", "nvcontainer", "nvdisplay", "nvidia", "nvtray",
                   "amdrs", "radeon", "amddvr", "igfx", "intelcp", "realtek", "rtkaud", "rthd", "wavessys", "easyanticheat", "eac_",
                   "beservice", "battleye", "vgc.exe", "vgtray", "faceit", "eseaclient", "xigncode", "gameguard", "nprotect", "ricochet",
                   "cheat", "vanguard", "ntoskrnl", "msmpeng", "nissrv", "securityhealth", "wlanext", "audiodg", "dwm.exe")

_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32")
_u32.GetForegroundWindow.restype = wintypes.HWND
_u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_k32.GetTickCount.restype = wintypes.DWORD


class _LastInput(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def is_protected(exe):
    low = (exe or "").lower()
    return low in PROTECTED or any(p in low for p in PROTECTED_PARTS)


def _file():
    base = paths.data_dir()
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "usage.json")


def _day(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def _empty():
    return {"v": VERSION, "since": 0.0, "last_focus": {}, "days": {}, "temps": {}}


def load():
    try:
        with open(_file(), encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and d.get("v") == VERSION and isinstance(d.get("days"), dict):
            d.setdefault("last_focus", {})
            d.setdefault("since", 0.0)
            d.setdefault("temps", {})
            return d
    except (OSError, ValueError):
        pass
    return _empty()


def idle_seconds():
    li = _LastInput(ctypes.sizeof(_LastInput), 0)
    if not _u32.GetLastInputInfo(ctypes.byref(li)):
        return 0.0
    return ((_k32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0


def _fg_pid():
    pid = wintypes.DWORD()
    h = _u32.GetForegroundWindow()
    if not h:
        return 0                                  # tela bloqueada ou nenhuma janela
    _u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    return pid.value


def read_now(game_fn=lambda: None, cpu=True):
    """Retrato do que roda agora (só leitura):
    {"apps": {exe: {"ram_mb", "cpu", "n", "since"}}, "fg": exe|None, "idle": bool, "gaming": bool, "game_exe": str}
    `cpu=False` pula a CPU (quem não precisa não atrapalha a medida da thread do observador, que divide os mesmos processos)."""
    ncpu = psutil.cpu_count() or 1
    win = (os.environ.get("SystemRoot") or r"C:\Windows").lower() + "\\"
    fgpid = _fg_pid()
    game = None
    try:
        game = game_fn()
    except Exception:
        game = None
    game_exe = ((game or {}).get("exe") or "").lower()
    apps, fg_name, fg_game = {}, None, False
    attrs = ["pid", "name", "exe", "memory_info", "create_time"] + (["cpu_percent"] if cpu else [])
    for p in psutil.process_iter(attrs):
        try:
            i = p.info
            name = (i["name"] or "").lower()
            path = (i["exe"] or "").lower()
            if not name or not path or path.startswith(win) or is_protected(name):
                continue                            # sem caminho = serviço que nem dá pra fechar; Windows e protegidos ficam de fora
            in_game_dir = any(g in path for g in mem.GAME_PATHS)
            if i["pid"] == fgpid:
                fg_name = name
                fg_game = in_game_dir and name not in mem.NOT_GAMES
            if in_game_dir or name == game_exe:
                continue                            # o jogo e o que vem na pasta dele não são alvo de dica
            a = apps.setdefault(name, {"ram_mb": 0.0, "cpu": 0.0, "n": 0, "since": float(i["create_time"] or 0)})
            a["ram_mb"] += (i["memory_info"].rss if i["memory_info"] else 0) / mem.MB
            a["cpu"] += (i.get("cpu_percent") or 0.0) / ncpu
            a["n"] += 1
            if i["create_time"]:
                a["since"] = min(a["since"], float(i["create_time"])) if a["since"] else float(i["create_time"])
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    idle = idle_seconds() >= IDLE_LIMIT
    return {"apps": apps, "fg": None if idle else fg_name, "idle": idle,
            "gaming": bool(game) or fg_game, "game_exe": game_exe}


# ------------------------------------------------------------ dá para fechar agora
# Fora da lista "Dá para fechar": voz e música (parar no meio incomoda), som e periféricos (perde o perfil), VPN (cai a
# proteção), gravação e ventoinhas. O Gerenciador de Processos continua mostrando e fechando qualquer um deles.
KEEP_OPEN = ("discord", "spotify", "spotifast", "soloist", "teams", "zoom", "teamspeak", "ts3client", "mumble", "whatsapp",
             "telegram", "fxsound", "voicemeeter", "nahimic", "sonar", "steelseries", "lghub", "logi", "razer", "synapse",
             "icue", "corsair", "armoury", "fancontrol", "afterburner", "rtss", "obs64",
             "obs32", "medal", "steamwebhelper", "eadesktop", "eabackgroundservice", "ealauncher", "upc.exe", "uplay",
             "ubisoft", "battle.net", "agent.exe", "gameoverlayui", "galaxyclient", "galaxycommunication", "epicgames", "riotclient", "claude", "codex", "msedgewebview2")
BG_MIN_MB, BG_MIN_GPU, BG_MIN_CPU = 80, 5.0, 3.0
VPN = ("vpn", "ksde", "wireguard", "warp-svc")                   # só entra com a VPN desligada
TUNNELS = ("vpn", "wintun", "wireguard", "tap-", "tun", "warp", "kaspersky", "nordlynx", "proton")


def vpn_up():
    """True se algum adaptador com cara de VPN está ligado (na dúvida, fica ligada e o app não é tocado)."""
    try:
        return any(s.isup and any(k in n.lower() for k in TUNNELS) for n, s in psutil.net_if_stats().items())
    except Exception:
        return True


def _visible_pids():
    """PIDs donos de alguma janela visível (minimizada também conta): é coisa que você deixou aberta."""
    out = set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        if _u32.IsWindowVisible(h) and _u32.GetWindowTextLengthW(h):
            pid = wintypes.DWORD()
            _u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
            out.add(pid.value)
        return True

    _u32.EnumWindows(each, 0)
    return out


def _session(pid):
    sid = wintypes.DWORD()
    return sid.value if _k32.ProcessIdToSessionId(pid, ctypes.byref(sid)) else None


def _gpu_by_pid(wait):
    """{pid: % da GPU 3D} medido durante `wait` segundos. Sem o contador do Windows, devolve {} (e espera igual)."""
    q = None
    try:
        import win32pdh
        q = win32pdh.OpenQuery()
        c = win32pdh.AddEnglishCounter(q, r"\GPU Engine(*engtype_3D)\Utilization Percentage")
        win32pdh.CollectQueryData(q)
    except Exception:
        time.sleep(wait)
        if q:
            win32pdh.CloseQuery(q)
        return {}
    time.sleep(wait)
    out = {}
    try:
        win32pdh.CollectQueryData(q)
        for inst, val in win32pdh.GetFormattedCounterArray(c, win32pdh.PDH_FMT_DOUBLE).items():
            parts = inst.split("_")
            if len(parts) > 1 and parts[0] == "pid" and parts[1].isdigit():
                out[int(parts[1])] = out.get(int(parts[1]), 0.0) + val
    except Exception:
        out = {}
    finally:
        win32pdh.CloseQuery(q)
    return out


def pick_closable(procs, visible, fg, game_exe="", never=(), silent=(), vpn_on=True, min_mb=BG_MIN_MB):
    """A escolha, sem ler o PC. procs: [{pid, ppid, name, path, session_ok, ram_mb, cpu, gpu}].
    Entra o programa inteiro (todos os processos com o mesmo nome) que roda escondido: sem janela, fora da frente,
    não é filho de um programa com janela, não é do Windows, protegido, jogo nem da lista KEEP_OPEN."""
    by_pid = {p["pid"]: p for p in procs}
    shown = set(visible) | {fg}

    def of_open_app(p):
        seen = set()
        while p and p["pid"] not in seen:
            seen.add(p["pid"])
            if p["name"] == "explorer.exe":             # quase tudo nasce dele: não vale como "programa aberto"
                return False
            if p["pid"] in shown:
                return True
            p = by_pid.get(p["ppid"])
        return False

    never = {x.lower() for x in never}
    apps, out_names = {}, set()
    for p in procs:
        name, path = p["name"], p["path"]
        if (not name or not path or not p["session_ok"] or is_protected(name) or name in never or name == game_exe
                or any(k in name for k in KEEP_OPEN) or (vpn_on and any(k in name for k in VPN)) or p["pid"] in silent or any(g in path for g in mem.GAME_PATHS) or of_open_app(p)):
            out_names.add(name)
            continue
        a = apps.setdefault(name, {"exe": name, "count": 0, "ram_mb": 0.0, "cpu": 0.0, "gpu": 0.0})
        a["count"] += 1
        for k in ("ram_mb", "cpu", "gpu"):
            a[k] += p[k]
    rows = [a for n, a in apps.items() if n not in out_names
            and (a["ram_mb"] >= min_mb or a["gpu"] >= BG_MIN_GPU or a["cpu"] >= BG_MIN_CPU)]
    # 1% de GPU ou CPU pesa na lista como 100 MB: num jogo, quem rouba quadro vem antes de quem só ocupa memória
    return sorted(rows, key=lambda a: -(a["ram_mb"] + 100 * (a["gpu"] + a["cpu"])))


def closable_now(game_fn=lambda: None, never=(), wait=1.0, silent=(), min_mb=BG_MIN_MB):
    """Programas escondidos que estão pesando agora (só leitura). Leva `wait` segundos para medir CPU e GPU."""
    ncpu = psutil.cpu_count() or 1
    win = (os.environ.get("SystemRoot") or r"C:\Windows").lower() + "\\"
    try:
        game_exe = ((game_fn() or {}).get("exe") or "").lower()
    except Exception:
        game_exe = ""
    handles = {}
    for p in psutil.process_iter():
        try:
            h = psutil.Process(p.pid)                   # objeto próprio: não atrapalha a medida de CPU das outras telas
            h.cpu_percent(None)
            handles[p.pid] = h
        except psutil.Error:
            pass
    gpu = _gpu_by_pid(wait)
    mine, own = _session(os.getpid()), os.getpid()
    procs = []
    for pid, h in handles.items():
        try:
            name = (h.name() or "").lower()
            try:
                path = (h.exe() or "").lower()
            except psutil.Error:
                path = ""
            procs.append({"pid": pid, "ppid": h.ppid(), "name": name,
                          "path": "" if path.startswith(win) else path,
                          "session_ok": pid != own and _session(pid) == mine,
                          "ram_mb": h.memory_info().rss / mem.MB, "cpu": h.cpu_percent(None) / ncpu,
                          "gpu": gpu.get(pid, 0.0)})
        except psutil.Error:
            pass
    return pick_closable(procs, _visible_pids(), _fg_pid(), game_exe, never, set(silent or ()), vpn_up(), min_mb)


class Observer:
    """Uma thread leve (uma leitura a cada 30 s) que soma o uso por programa, por dia."""

    def __init__(self, game_fn=lambda: None, temp_fn=lambda: None):
        self._game_fn, self._temp_fn = game_fn, temp_fn
        self._lock = threading.RLock()
        self._data = load()
        self._stop = threading.Event()
        self._th = None
        self._last, self._saved = None, time.time()

    @property
    def running(self):
        return bool(self._th and self._th.is_alive())

    def start(self):
        if self.running:
            return
        self._stop.clear()
        self._last = None
        self._th = threading.Thread(target=self._loop, daemon=True, name="usage")
        self._th.start()

    def stop(self):
        self._stop.set()
        th = self._th
        if th and th is not threading.current_thread():
            th.join(2)
        self._th = None
        self.save()

    def _loop(self):
        try:
            read_now(self._game_fn)                  # a primeira leitura de CPU é sempre 0: só aquece
        except Exception:
            pass
        while not self._stop.wait(SAMPLE):
            try:
                self.sample()
            except Exception:
                pass

    def sample(self):
        now = time.time()
        snap = read_now(self._game_fn)
        try:
            snap["temp"] = self._temp_fn()
        except Exception:
            snap["temp"] = None
        dt = SAMPLE if self._last is None else now - self._last
        if dt > SAMPLE * 3:                          # o PC dormiu: não vale pelo tempo todo
            dt = SAMPLE
        self._last = now
        self.apply(snap, dt, now)
        if now - self._saved >= SAVE_EVERY:
            self.save()

    def apply(self, snap, dt, now):
        """Soma uma leitura nos números do dia. (Separado de `sample` para testar sem ler o PC.)"""
        with self._lock:
            d = self._data
            if not d.get("since"):
                d["since"] = now
            today = d["days"].setdefault(_day(now), {})
            lf = d["last_focus"]
            gaming = snap["gaming"]
            temp = snap.get("temp") or {}
            tc, tg = temp.get("cpu"), temp.get("gpu")
            if tc is not None or tg is not None:
                t = d.setdefault("temps", {}).setdefault(_day(now), {})
                for key, val in (("c", tc), ("g", tg)) + ((("gc", tc), ("gg", tg)) if gaming else ()):
                    if val is None:
                        continue
                    t[key + "s"] = t.get(key + "s", 0.0) + val * dt      # soma °C·s (média = soma / tempo)
                    t[key + "t"] = t.get(key + "t", 0.0) + dt
                    t[key + "m"] = max(t.get(key + "m", 0.0), val)       # pico do dia
            for exe, a in snap["apps"].items():
                fg = exe == snap["fg"]
                if a["ram_mb"] < MIN_MB and not fg:
                    continue
                r = today.setdefault(exe, {"run": 0.0, "fg": 0.0, "ram": 0.0, "cpu": 0.0, "pmax": 0,
                                           "g": 0.0, "gram": 0.0, "gcpu": 0.0, "gfg": 0.0})
                r["run"] += dt
                r["ram"] += a["ram_mb"] * dt
                r["cpu"] += a["cpu"] * dt
                r["pmax"] = max(r["pmax"], a["n"])
                if tc is not None:                                   # temperatura da CPU com este programa aberto
                    r["tc"] = r.get("tc", 0.0) + tc * dt
                    r["tt"] = r.get("tt", 0.0) + dt
                if fg:
                    r["fg"] += dt
                    lf[exe] = now
                if gaming:
                    r["g"] += dt
                    r["gram"] += a["ram_mb"] * dt
                    r["gcpu"] += a["cpu"] * dt
                    if fg:
                        r["gfg"] += dt
            if snap["fg"] and snap["fg"] not in today and not is_protected(snap["fg"]):
                today[snap["fg"]] = {"run": dt, "fg": dt, "ram": 0.0, "cpu": 0.0, "pmax": 1,
                                     "g": 0.0, "gram": 0.0, "gcpu": 0.0, "gfg": 0.0}
                lf[snap["fg"]] = now
            self._prune(now)

    def _prune(self, now):
        cutoff = _day(now - KEEP_DAYS * 86400)
        d = self._data
        for k in [k for k in d["days"] if k < cutoff]:
            del d["days"][k]
        temps = d.setdefault("temps", {})
        for k in [k for k in temps if k < cutoff]:
            del temps[k]
        for k in [k for k, t in d["last_focus"].items() if t < now - KEEP_DAYS * 86400]:
            del d["last_focus"][k]

    def save(self):
        with self._lock:
            path = _file()
            try:
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self._data, f, separators=(",", ":"))
                os.replace(tmp, path)
                self._saved = time.time()
            except OSError:
                pass

    def data(self):
        with self._lock:
            return json.loads(json.dumps(self._data))

    def clear(self):
        with self._lock:
            self._data = _empty()
        try:
            os.remove(_file())
        except OSError:
            pass

    def size_kb(self):
        try:
            return round(os.path.getsize(_file()) / 1024)
        except OSError:
            return 0


def stats(data, now, window_days=7):
    """Junta os últimos `window_days` dias por programa.
    -> {"apps": {exe: {fg_s, run_s, ram_avg, cpu_avg, pmax, g_s, g_ram_avg, g_cpu_avg, gfg_s, last_focus, temp_avg}},
        "active_days", "observed_days", "since",
        "temp": {cpu_avg, cpu_max, gpu_avg, gpu_max, g_cpu_avg, g_cpu_max, g_gpu_avg, g_gpu_max} (None quando não há leitura)}"""
    first = _day(now - (window_days - 1) * 86400)
    per, active = {}, set()
    for day, apps in data.get("days", {}).items():
        if day < first:
            continue
        active.add(day)
        for exe, r in apps.items():
            s = per.setdefault(exe, {"fg_s": 0.0, "run_s": 0.0, "ram_ms": 0.0, "cpu_ms": 0.0, "pmax": 0,
                                     "g_s": 0.0, "g_ram_ms": 0.0, "g_cpu_ms": 0.0, "gfg_s": 0.0})
            s["fg_s"] += r.get("fg", 0)
            s["run_s"] += r.get("run", 0)
            s["ram_ms"] += r.get("ram", 0)
            s["cpu_ms"] += r.get("cpu", 0)
            s["pmax"] = max(s["pmax"], r.get("pmax", 0))
            s["g_s"] += r.get("g", 0)
            s["g_ram_ms"] += r.get("gram", 0)
            s["g_cpu_ms"] += r.get("gcpu", 0)
            s["gfg_s"] += r.get("gfg", 0)
            s["tc"] = s.get("tc", 0.0) + r.get("tc", 0)
            s["tt"] = s.get("tt", 0.0) + r.get("tt", 0)
    tsum = {}
    for day, t in data.get("temps", {}).items():
        if day < first:
            continue
        for k, v in t.items():
            tsum[k] = max(tsum.get(k, 0.0), v) if k.endswith("m") else tsum.get(k, 0.0) + v

    def avg(k):
        return round(tsum[k + "s"] / tsum[k + "t"], 1) if tsum.get(k + "t") else None

    temp = {"cpu_avg": avg("c"), "cpu_max": tsum.get("cm"), "gpu_avg": avg("g"), "gpu_max": tsum.get("gm"),
            "g_cpu_avg": avg("gc"), "g_cpu_max": tsum.get("gcm"), "g_gpu_avg": avg("gg"), "g_gpu_max": tsum.get("ggm")}
    lf = data.get("last_focus", {})
    for exe, s in per.items():
        s["ram_avg"] = s["ram_ms"] / s["run_s"] if s["run_s"] else 0.0
        s["cpu_avg"] = s["cpu_ms"] / s["run_s"] if s["run_s"] else 0.0
        s["g_ram_avg"] = s["g_ram_ms"] / s["g_s"] if s["g_s"] else 0.0
        s["g_cpu_avg"] = s["g_cpu_ms"] / s["g_s"] if s["g_s"] else 0.0
        s["last_focus"] = lf.get(exe, 0.0)
        s["temp_avg"] = round(s["tc"] / s["tt"], 1) if s.get("tt") else None
    since = data.get("since") or 0.0
    return {"apps": per, "active_days": len(active), "since": since, "temp": temp,
            "observed_days": (now - since) / 86400 if since else 0.0}
