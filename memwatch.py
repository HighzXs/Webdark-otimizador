"""Memória por dentro e vigia de pressão (só leitura, nada é "limpo" à força).

- `breakdown()`: o que o Gerenciador de Tarefas mostra (em uso, comprimida, em cache, livre, confirmada) mais as
  leituras do disco por falta de RAM (falhas graves por segundo), pelos contadores do Windows (PDH, sem PowerShell).
- `top_ram()`: quem mais ocupa a RAM agora, somando os processos de cada programa.
- `PressureWatch`: thread leve (uma leitura PDH a cada 15 s, uma lista de processos por minuto) que guarda quando a
  RAM apertou (e quem usava) e acha programas que crescem sem parar (possível vazamento de memória).
- `mmagent_info()` / `mmagent_enable()`: compressão de memória e combinação de páginas (Get-MMAgent, só admin).
"""
import collections
import ctypes
import json
import os
import threading
import time
from ctypes import wintypes

import psutil

import backend as bk
import mem

MB = 1024 * 1024
GB = 1024 * MB

# ---------------------------------------------------------------------------- PDH
# Nomes em inglês (PdhAddEnglishCounterW): o Windows em português traduz os contadores e o nome local não serve.
COUNTERS = {
    "standby_core": r"\Memory\Standby Cache Core Bytes",
    "standby_normal": r"\Memory\Standby Cache Normal Priority Bytes",
    "standby_reserve": r"\Memory\Standby Cache Reserve Bytes",
    "free": r"\Memory\Free & Zero Page List Bytes",
    "modified": r"\Memory\Modified Page List Bytes",
    "commit": r"\Memory\Committed Bytes",
    "commit_limit": r"\Memory\Commit Limit",
    "hard_faults": r"\Memory\Pages Input/sec",           # páginas lidas do disco porque não estavam na RAM
    "pf_usage": r"\Paging File(_Total)\% Usage",
}
PDH_FMT_DOUBLE = 0x00000200


class _PdhValue(ctypes.Structure):
    _fields_ = [("CStatus", wintypes.DWORD), ("doubleValue", ctypes.c_double)]   # o union começa alinhado em 8


class Counters:
    """Uma consulta PDH aberta uma vez e reaproveitada. Contador que não existe neste Windows fica None."""

    def __init__(self):
        self._lock = threading.Lock()
        self._q = None
        self._c = {}
        self._last = {}
        try:
            self._pdh = ctypes.WinDLL("pdh")
            q = ctypes.c_void_p()
            if self._pdh.PdhOpenQueryW(None, None, ctypes.byref(q)) != 0:
                return
            self._q = q
            for key, path in COUNTERS.items():
                h = ctypes.c_void_p()
                if self._pdh.PdhAddEnglishCounterW(self._q, ctypes.c_wchar_p(path), None, ctypes.byref(h)) == 0:
                    self._c[key] = h
            self._pdh.PdhCollectQueryData(self._q)      # a taxa (por segundo) precisa de duas coletas
        except (OSError, AttributeError):
            self._q = None

    def read(self):
        """Coleta agora. A taxa por segundo é a média desde a coleta anterior."""
        if self._q is None:
            return {}
        with self._lock:
            out = {}
            if self._pdh.PdhCollectQueryData(self._q) != 0:
                return dict(self._last)
            for key, h in self._c.items():
                v = _PdhValue()
                if self._pdh.PdhGetFormattedCounterValue(h, PDH_FMT_DOUBLE, None, ctypes.byref(v)) == 0 and v.CStatus in (0, 1):
                    out[key] = v.doubleValue
            self._last = out
            return dict(out)


_counters = None
_counters_lock = threading.Lock()


def counters():
    global _counters
    with _counters_lock:
        if _counters is None:
            _counters = Counters()
        return _counters


# ------------------------------------------------------------------ memória por dentro
def _compressed_bytes():
    """RAM ocupada pelo processo "Memory Compression" (páginas comprimidas). None se o Windows não deixar ler."""
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() in ("memory compression", "memcompression"):
                return p.memory_info().rss
        except psutil.Error:
            return None
    return None


def level(avail_pct, commit_pct, hard_faults=0):
    """ok / alta / critica. Pouca RAM disponível, memória confirmada perto do limite ou muita leitura do disco."""
    if avail_pct < 5 or commit_pct >= 97:
        return "critica"
    if avail_pct < 10 or commit_pct >= 90 or (avail_pct < 15 and hard_faults >= 1500):
        return "alta"
    return "ok"


def _snapshot(c=None):
    vm = psutil.virtual_memory()
    c = c if c is not None else counters().read()
    commit, limit = c.get("commit"), c.get("commit_limit")
    commit_pct = round(commit * 100 / limit, 1) if commit and limit else 0.0
    avail_pct = round(vm.available * 100 / vm.total, 1) if vm.total else 100.0
    hf = c.get("hard_faults") or 0.0
    return vm, c, avail_pct, commit_pct, hf


def breakdown():
    vm, c, avail_pct, commit_pct, hf = _snapshot()
    standby = sum(c.get(k) or 0 for k in ("standby_core", "standby_normal", "standby_reserve")) if c else None
    return {
        "total": vm.total, "avail": vm.available, "used": vm.total - vm.available, "percent": vm.percent,
        "avail_pct": avail_pct,
        "standby": standby,                                    # cache: o Windows devolve na hora quando alguém precisa
        "free": c.get("free"), "modified": c.get("modified"),
        "compressed": _compressed_bytes(),
        "commit": c.get("commit"), "commit_limit": c.get("commit_limit"), "commit_pct": commit_pct,
        "hard_faults": round(hf), "pf_usage": round(c["pf_usage"], 1) if c.get("pf_usage") is not None else None,
        "level": level(avail_pct, commit_pct, hf),
        "pdh": bool(c),
    }


# --------------------------------------------------------------------- quem mais usa
SKIP = {"system idle process", "memory compression", "memcompression", "registry", "secure system", "system"}
WINDOWS_PARTS = ("svchost.exe", "dwm.exe", "csrss.exe", "lsass.exe", "wininit.exe", "services.exe", "smss.exe",
                 "fontdrvhost.exe", "winlogon.exe", "searchindexer.exe", "msmpeng.exe", "explorer.exe")


def _by_name():
    """{nome: {"rss", "private", "n"}} somando os processos de cada programa."""
    out = {}
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            name = (p.info["name"] or "").lower()
            mi = p.info["memory_info"]
            if not name or name in SKIP or mi is None:
                continue
            a = out.setdefault(name, {"rss": 0, "private": 0, "n": 0})
            a["rss"] += mi.rss
            a["private"] += getattr(mi, "private", 0) or 0
            a["n"] += 1
        except psutil.Error:
            continue
    return out


def top_ram(n=8, data=None):
    data = data if data is not None else _by_name()
    rows = sorted(data.items(), key=lambda kv: -kv[1]["rss"])[:n]
    return [{"name": k, "rss": v["rss"], "private": v["private"], "count": v["n"], "windows": k in WINDOWS_PARTS}
            for k, v in rows]


# ---------------------------------------------------------------------- vigia
def _data_file():
    base = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "FaxinaVarzea")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "mem_pressure.json")


class PressureWatch:
    """Guarda os apertos de memória (com o jogo e quem mais usava) e os programas que crescem sem parar.
    Leve: PDH a cada 15 s (sem PowerShell) e uma lista de processos por minuto. Grava só quando um aperto termina."""

    TICK = 15
    PROC_EVERY = 4               # lista de processos a cada 4 leituras (1 min)
    KEEP_EVENTS = 30
    KEEP_DAYS = 14
    LEAK_WINDOW = 60             # minutos de histórico por programa
    LEAK_MIN_MINUTES = 30
    LEAK_MIN_GROWTH = 400 * MB

    AUTO_GAP = 300               # liberar sozinho no máximo a cada 5 min

    def __init__(self, game_fn=lambda: None, auto_fn=lambda: None):
        self._game_fn = game_fn
        self._auto_fn = auto_fn      # {"on", "free_mb", "game_only"} das preferências (mem_free_auto), ou None
        self._auto_last, self._auto_count, self._auto_freed = 0.0, 0, 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._events = self._load()
        self._open = None         # aperto em andamento
        self._bad = self._good = 0
        self._hist = collections.defaultdict(lambda: collections.deque(maxlen=self.LEAK_WINDOW))   # nome -> (t, private)
        self._thread = None

    # ---- persistência
    def _load(self):
        try:
            with open(_data_file(), encoding="utf-8") as f:
                ev = json.load(f)
            return ev if isinstance(ev, list) else []
        except (OSError, ValueError):
            return []

    def _save(self):
        try:
            with open(_data_file(), "w", encoding="utf-8") as f:
                json.dump(self._events, f)
        except OSError:
            pass

    # ---- ciclo
    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        with self._lock:
            if self._open:
                self._close_event()

    def _loop(self):
        tick = 0
        while not self._stop.wait(self.TICK):
            try:
                self._step(tick)
            except Exception:
                pass
            tick += 1

    def _game(self):
        """O jogo do Modo game; sem ele, o programa da frente se estiver numa pasta de jogos."""
        try:
            g = self._game_fn() or {}
            if g.get("name") or g.get("exe"):
                return g.get("name") or g.get("exe")
        except Exception:
            pass
        try:
            p = psutil.Process(mem._foreground_pid())
            name, path = p.name().lower(), p.exe().lower()
            if name not in mem.NOT_GAMES and any(gp in path for gp in mem.GAME_PATHS):
                return p.name()
        except Exception:
            pass
        return None

    def _step(self, tick):
        vm, c, avail_pct, commit_pct, hf = _snapshot()
        lv = level(avail_pct, commit_pct, hf)
        self._auto_free(c)
        procs = None
        if tick % self.PROC_EVERY == 0:
            procs = _by_name()
            now = time.time()
            with self._lock:
                for name, v in procs.items():
                    self._hist[name].append((now, v["private"] or v["rss"]))
                for name in [k for k in self._hist if k not in procs]:
                    del self._hist[name]                       # fechou: o histórico some junto
        with self._lock:
            if lv != "ok":
                self._bad += 1
                self._good = 0
                if self._bad >= 2:                             # duas leituras seguidas (30 s): não conta pico de um instante
                    worse = self._open is None or avail_pct < self._open["min_avail_pct"] or commit_pct > self._open["max_commit_pct"]
                    if self._open is None:
                        self._open = {"start": time.time(), "end": None, "level": lv, "min_avail_pct": avail_pct,
                                      "min_avail": vm.available, "max_commit_pct": commit_pct, "max_faults": round(hf),
                                      "total": vm.total, "game": self._game(), "top": []}
                    o = self._open
                    o["min_avail_pct"] = min(o["min_avail_pct"], avail_pct)
                    o["min_avail"] = min(o["min_avail"], vm.available)
                    o["max_commit_pct"] = max(o["max_commit_pct"], commit_pct)
                    o["max_faults"] = max(o["max_faults"], round(hf))
                    if lv == "critica":
                        o["level"] = "critica"
                    o["game"] = o["game"] or self._game()
                    if worse or not o["top"]:
                        o["top"] = top_ram(4, procs if procs is not None else _by_name())
            else:
                self._good += 1
                self._bad = 0
                if self._open and self._good >= 2:
                    self._close_event()

    def _close_event(self):
        o, self._open = self._open, None
        o["end"] = time.time()
        cut = time.time() - self.KEEP_DAYS * 86400
        self._events = [e for e in self._events if e.get("start", 0) >= cut][-(self.KEEP_EVENTS - 1):] + [o]
        self._save()

    def _auto_free(self, c):
        """Como o ISLC: só quando a RAM livre de verdade (lista livre) cai abaixo do limite e o cache passa de 1 GB.
        Esvazia a lista modificada e o cache; nunca a memória dos programas."""
        try:
            cfg = self._auto_fn() or {}
        except Exception:
            cfg = {}
        if not cfg.get("on") or time.time() - self._auto_last < self.AUTO_GAP:
            return
        free = c.get("free")
        standby = sum(c.get(k) or 0 for k in ("standby_core", "standby_normal", "standby_reserve"))
        if free is None or free >= int(cfg.get("free_mb") or 1024) * MB or standby < GB:
            return
        if cfg.get("game_only", True) and not self._game():
            return
        self._auto_last = time.time()
        r = free_memory(FREE_PRESETS["jogo"])
        if r.get("ok"):
            with self._lock:
                self._auto_count += 1
                self._auto_freed += r.get("freed", 0)

    # ---- leitura
    def leaks(self):
        """Programas cuja memória própria só cresce: +400 MB e +50% em pelo menos 30 min, subindo em 80% das leituras."""
        out = []
        with self._lock:
            items = [(k, list(v)) for k, v in self._hist.items()]
        for name, h in items:
            if len(h) < 3 or name in WINDOWS_PARTS:
                continue
            (t0, b0), (t1, b1) = h[0], h[-1]
            minutes = (t1 - t0) / 60
            grow = b1 - b0
            if minutes < self.LEAK_MIN_MINUTES or grow < self.LEAK_MIN_GROWTH or (b0 and grow < b0 * 0.5):
                continue
            ups = sum(1 for i in range(1, len(h)) if h[i][1] >= h[i - 1][1])
            if ups < 0.8 * (len(h) - 1):
                continue
            out.append({"name": name, "from": b0, "to": b1, "minutes": round(minutes), "per_hour": round(grow * 60 / minutes)})
        out.sort(key=lambda x: -x["per_hour"])
        return out[:5]

    def report(self):
        with self._lock:
            ev = list(self._events)
            cur = dict(self._open) if self._open else None
            watching = self._thread is not None and self._thread.is_alive()
        return {"events": ev[::-1], "now": cur, "leaks": self.leaks(), "watching": watching,
                "tracked_minutes": self._tracked_minutes(),
                "auto": {"count": self._auto_count, "freed": self._auto_freed, "last": self._auto_last or None}}

    def _tracked_minutes(self):
        with self._lock:
            best = max((v[-1][0] - v[0][0] for v in self._hist.values() if len(v) > 1), default=0)
        return round(best / 60)

    def clear(self):
        with self._lock:
            self._events = []
            self._save()


# --------------------------------------------------------- compressão de memória (MMAgent)
def mmagent_info():
    """{"compression": bool, "combining": bool} ou None se não deu para ler (Get-MMAgent pede administrador)."""
    out = bk.ps("try{Get-MMAgent|Select-Object MemoryCompression,PageCombining|ConvertTo-Json -Compress}catch{''}", timeout=30)
    try:
        d = json.loads(out.strip() or "null")
    except ValueError:
        return None
    if not isinstance(d, dict):
        return None
    return {"compression": bool(d.get("MemoryCompression")), "combining": bool(d.get("PageCombining"))}


def mmagent_enable(what):
    """Volta a ligar o que o Windows traz ligado. Só religa: desligar a compressão não dá FPS e piora PC com pouca RAM."""
    flag = {"compression": "-MemoryCompression", "combining": "-PageCombining"}.get(what)
    if not flag:
        return False, "Opção desconhecida."
    out = bk.ps(f"try{{Enable-MMAgent {flag} -EA Stop;'OK'}}catch{{'FAIL|'+$_.Exception.Message}}", timeout=60).strip()
    if out.endswith("OK"):
        name = "Compressão de memória" if what == "compression" else "Combinação de páginas"
        return True, f"{name} ligada de novo. Reinicie o PC para valer."
    return False, out.split("|", 1)[-1][:200] or "Falhou."


# ------------------------------------------------------- liberar memória (como o menu Empty do RAMMap)
# O que o RAMMap faz por baixo: NtSetSystemInformation(SystemMemoryListInformation, comando) com o privilégio
# SeProfileSingleProcessPrivilege, e SetSystemFileCacheSize(-1, -1) com SeIncreaseQuotaPrivilege para o cache do sistema.
# Tudo pede administrador. Nada se perde: o Windows só joga fora cópias (cache) ou manda para o disco o que já estava
# pronto para ir. O custo é ler de novo do disco o que for usado depois.
SYSTEM_MEMORY_LIST_INFORMATION = 80
MEM_CMD = {"working_sets": 2, "modified": 3, "standby": 4, "standby_low": 5}
FREE_ACTIONS = {
    # id: (nome, como chama, o que faz)
    "working_sets": ("Esvaziar a memória dos programas", "cmd",
                     "Manda para o disco a memória que cada programa tem reservada. Libera muito na hora, mas o que estiver "
                     "aberto volta a ler do disco quando você usar (pode engasgar ao trocar de janela)."),
    "system_ws": ("Esvaziar o cache do sistema", "filecache",
                  "Solta o cache de arquivos do próprio Windows. O Windows enche de novo conforme usa."),
    "modified": ("Gravar a lista modificada", "cmd",
                 "Grava no disco as páginas que estavam esperando para ir, e elas viram cache. Não atrapalha nada."),
    "standby_low": ("Esvaziar o cache de baixa prioridade", "cmd",
                    "Joga fora só o cache que o Windows considera menos útil (prioridade 0). É o mais leve de todos."),
    "standby": ("Esvaziar todo o cache (lista de espera)", "cmd",
                "Joga fora todo o cache. A RAM aparece livre, mas o que você abrir em seguida carrega do disco. "
                "Só ajuda se um jogo engasga porque a RAM livre chega perto de zero."),
}
FREE_ORDER = ("working_sets", "system_ws", "modified", "standby_low", "standby")   # a mesma ordem do RAMMap
FREE_PRESETS = {
    "leve": ("modified", "standby_low"),
    "jogo": ("modified", "standby"),                                   # o que o ISLC e similares fazem contra engasgo
    "tudo": FREE_ORDER,
}


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class _TOKEN_PRIVILEGES(ctypes.Structure):
    _fields_ = [("PrivilegeCount", wintypes.DWORD), ("Luid", _LUID), ("Attributes", wintypes.DWORD)]


def _enable_privilege(name):
    """Liga um privilégio no token do WebDark. Só funciona como administrador (o token tem, mas vem desligado)."""
    try:
        adv = ctypes.WinDLL("advapi32", use_last_error=True)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    except (OSError, AttributeError):
        return False
    adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    adv.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.POINTER(_LUID)]
    adv.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL, ctypes.POINTER(_TOKEN_PRIVILEGES),
                                          wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    tok = wintypes.HANDLE()
    if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0020 | 0x0008, ctypes.byref(tok)):   # ADJUST | QUERY
        return False
    try:
        tp = _TOKEN_PRIVILEGES(1, _LUID(), 0x00000002)                                       # SE_PRIVILEGE_ENABLED
        if not adv.LookupPrivilegeValueW(None, name, ctypes.byref(tp.Luid)):
            return False
        ctypes.set_last_error(0)
        if not adv.AdjustTokenPrivileges(tok, False, ctypes.byref(tp), 0, None, None):
            return False
        return ctypes.get_last_error() != 1300                                               # ERROR_NOT_ALL_ASSIGNED
    finally:
        k32.CloseHandle(tok)


def _mem_command(cmd):
    """NTSTATUS de NtSetSystemInformation(SystemMemoryListInformation, cmd). 0 = deu certo."""
    nt = ctypes.WinDLL("ntdll")
    nt.NtSetSystemInformation.argtypes = [ctypes.c_int, ctypes.c_void_p, wintypes.ULONG]
    nt.NtSetSystemInformation.restype = ctypes.c_long
    c = ctypes.c_int(cmd)
    return nt.NtSetSystemInformation(SYSTEM_MEMORY_LIST_INFORMATION, ctypes.byref(c), ctypes.sizeof(c))


def _flush_file_cache():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.SetSystemFileCacheSize.argtypes = [ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
    minus1 = ctypes.c_size_t(-1).value
    return bool(k32.SetSystemFileCacheSize(minus1, minus1, 0))


_free_lock = threading.Lock()


def free_memory(actions):
    """Roda as ações na ordem do RAMMap. Devolve {"ok", "msg", "freed", "steps": [{id, name, ok, freed}], "before", "after"}.
    Só uma limpeza por vez."""
    acts = [a for a in FREE_ORDER if a in set(actions or ())]
    if not acts:
        return {"ok": False, "msg": "Escolha o que liberar."}
    if not _free_lock.acquire(blocking=False):
        return {"ok": False, "msg": "Já estou liberando memória. Espere terminar."}
    try:
        prof = _enable_privilege("SeProfileSingleProcessPrivilege")
        quota = _enable_privilege("SeIncreaseQuotaPrivilege") if "system_ws" in acts else False
        before = psutil.virtual_memory().available
        steps, last = [], before
        for a in acts:
            name, kind, _ = FREE_ACTIONS[a]
            try:
                if kind == "cmd":
                    ok = prof and _mem_command(MEM_CMD[a]) == 0
                else:
                    ok = quota and _flush_file_cache()
            except (OSError, AttributeError):
                ok = False
            now = psutil.virtual_memory().available
            steps.append({"id": a, "name": name, "ok": bool(ok), "freed": max(0, now - last)})
            last = now
        after = psutil.virtual_memory().available
        freed = max(0, after - before)
        done = sum(1 for s in steps if s["ok"])
        if not done:
            return {"ok": False, "msg": "O Windows não deixou liberar. Abra o WebDark como administrador.", "steps": steps}
        return {"ok": True, "freed": freed, "before": before, "after": after, "steps": steps,
                "msg": f"Liberei {round(freed / MB):,} MB ({done} de {len(steps)} etapas).".replace(",", ".")}
    finally:
        _free_lock.release()
