"""Benchmark ajuste por ajuste: mede cada ajuste sem risco desligado e ligado, e volta ao que era.

- Carga: SHA-256 em todas as threads (o hashlib solta o GIL), então força o processador inteiro. Não força a placa de vídeo.
- Mede: velocidade (MB/s), temperatura, limitação (limite.current) e quantas vezes o PC parou.
- O estado vai para bench.json ANTES de qualquer mudança: se o app fechar no meio, a próxima abertura sabe o que desfazer.
- Ajustes que pedem reiniciar ficam para o fim: uma tarefa agendada (maior privilégio, no login) reabre o app com --bench.
"""
import contextlib
import ctypes
import hashlib
import json
import os
import subprocess
import sys
from xml.sax.saxutils import escape
import tempfile
import threading
import time
import traceback

import psutil

import backend as bk
import bugreport
import limite
import paths
import regtweaks
import svcopt
import system
import tweakstore

NO_WINDOW = 0x08000000
TASK = "WebDarkBenchmark"
ARG = "--bench"

WARMUP, SECONDS, COOL = 15, 60, 30     # s por medição: aquece, mede, esfria
SETTLE = 240                           # s depois de ligar o PC: o Windows ainda está subindo programas
HOT = 95                               # média de HOT_SECS acima disso corta a medição
HOT_SECS = 10
SPEED = 0.05                           # diferença de velocidade que conta (5%)
TEMP = 4                               # diferença de temperatura que conta (°C)
REBOOT_WAIT = 60                       # s de aviso antes de reiniciar


def _path():
    return os.path.join(paths.data_dir(), "bench.json")


def load():
    try:
        with open(_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(state):
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, _path())


def pending():
    """Há um teste esperando o PC reiniciar?"""
    s = load()
    return s.get("phase") == "run" and bool(s.get("boot"))


# ------------------------------------------------------------------ os ajustes
def _find(key):
    for t in regtweaks.REG_TWEAKS:
        if t.key == key:
            return "reg", t
    return "sys", next(t for t in system.SYS_TWEAKS if t.key == key)


def _keys(key):
    return ["applied:" + key, "reg:" + key, "svcmode:" + key, key]


def candidates():
    """Os ajustes sem risco que existem neste PC, com o estado de agora. Os que pedem reiniciar vão para o fim."""
    out = []
    states = system.service_states()
    for t in list(regtweaks.REG_TWEAKS) + list(system.SYS_TWEAKS):
        if t.risk or t.legacy:
            continue
        only_if = getattr(t, "only_if", None)
        try:
            if only_if is not None and not only_if():
                continue
            on = regtweaks.state(t) if t in regtweaks.REG_TWEAKS else system.tweak_state(t, states)
        except Exception:
            continue
        if on is None:
            continue
        out.append({"key": t.key, "name": t.name, "on0": bool(on), "reboot": bool(getattr(t, "reboot", False)),
                    "manual": tweakstore.get("svcmode:" + t.key) == "Manual",
                    "store": {k: tweakstore.get(k) for k in _keys(t.key)},
                    "svc": {n: v for n, v in svcopt._load_orig().items() if n in getattr(t, "on_modes", {})},
                    "names": list(getattr(t, "on_modes", {}))})
    return sorted(out, key=lambda x: x["reboot"])


def restore_records(item):
    """Depois de voltar ao estado original: o que o WebDark "lembra" ter mudado volta a ser o de antes do teste."""
    for k, v in (item.get("store") or {}).items():
        if v is None:
            tweakstore.drop(k)
        else:
            tweakstore.set_value(k, v)
    if item.get("names"):
        with contextlib.suppress(OSError), svcopt.edit_orig() as orig:
            for n in item["names"]:
                orig.pop(n, None)
            orig.update(item.get("svc") or {})


def set_tweak(item, on):
    """-> (ok, mensagem)"""
    kind, t = _find(item["key"])
    if kind == "reg":
        return regtweaks.apply(t, on)
    return system.apply_tweak(t, on, item.get("manual", False))


# ------------------------------------------------------------------ a medição
def _awake():
    n = ctypes.c_ulonglong()
    ctypes.windll.kernel32.QueryUnbiasedInterruptTime(ctypes.byref(n))
    return n.value / 1e7


def _burn(stop, counts, i):
    buf = bytes(1 << 20)
    while not stop.is_set():
        hashlib.sha256(buf).digest()
        counts[i] += 1


def measure(temp_fn, cancel, warmup=WARMUP, seconds=SECONDS):
    """-> {"speed": MB/s, "temp", "peak", "limit": % médio, "stalls", "hot": cortado por calor} ou None se cancelado."""
    n = os.cpu_count() or 4
    stop, counts = threading.Event(), [0] * n
    threads = [threading.Thread(target=_burn, args=(stop, counts, i), daemon=True) for i in range(n)]
    temps, limits, stalls, hot = [], [], 0, False
    start = last = _awake()
    base = None                                          # (hora, contagem) no fim do aquecimento
    try:
        for t in threads:
            t.start()
        while True:
            if cancel.wait(1):
                return None
            now = _awake()
            if now - last >= 2.0:
                stalls += 1
            last = now
            try:
                c = (temp_fn() or {}).get("cpu")
            except Exception:
                c = None
            if c is not None:
                temps.append(c)
            if base is None:
                if now - start >= warmup:
                    base = (now, sum(counts))
            else:
                v = limite.current()
                if v is not None:
                    limits.append(v)
                if now - base[0] >= seconds:
                    break
            recent = temps[-HOT_SECS:]
            if len(recent) == HOT_SECS and sum(recent) / HOT_SECS >= HOT:
                hot = True
                if base is None or now - base[0] < 5:            # cortou antes de medir: mede o mínimo
                    base = base or (now, sum(counts))
                    cancel.wait(5)
                break
        speed = (sum(counts) - base[1]) / max(_awake() - base[0], 1e-6)
    finally:
        stop.set()
        for t in threads:
            t.join(2)
    used = temps[-seconds:]
    return {"speed": round(speed, 1), "temp": round(sum(used) / len(used), 1) if used else None,
            "peak": max(used) if used else None, "limit": round(sum(limits) / len(limits), 1) if limits else None,
            "stalls": stalls, "hot": hot}


def judge(off, on):
    """Compara o ajuste ligado com o desligado -> "melhorou" | "piorou" | "troca" | "igual"."""
    speed = (on["speed"] / off["speed"] - 1) if off["speed"] else 0.0
    temp = (on["temp"] - off["temp"]) if on.get("temp") is not None and off.get("temp") is not None else 0.0
    stalls = on["stalls"] - off["stalls"]
    faster, slower = speed >= SPEED, speed <= -SPEED
    hotter, cooler = temp >= TEMP, temp <= -TEMP
    if (faster and hotter) or (slower and cooler):
        return "troca"
    if faster or cooler or stalls <= -2:
        return "melhorou"
    if slower or hotter or stalls >= 2:
        return "piorou"
    return "igual"


def result(item, off, on):
    return {"key": item["key"], "name": item["name"], "on0": item["on0"], "verdict": judge(off, on), "off": off, "on": on,
            "speed": round((on["speed"] / off["speed"] - 1) * 100, 1) if off["speed"] else 0.0,
            "temp": round(on["temp"] - off["temp"], 1) if on.get("temp") is not None and off.get("temp") is not None else None}


# ------------------------------------------------------------------ tarefa e reinício
def _run(*args):
    return subprocess.run(args, capture_output=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW, timeout=30).returncode == 0


def schedule():
    args = ARG if getattr(sys, "frozen", False) else f'"{os.path.abspath(sys.argv[0])}" {ARG}'
    fd, path = tempfile.mkstemp(suffix=".xml")
    try:
        with os.fdopen(fd, "w", encoding="utf-16") as f:
            f.write(task_xml(f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}", sys.executable, args))
        return _run("schtasks", "/create", "/tn", TASK, "/xml", path, "/f")
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def task_xml(user, exe, args):
    """Pelo XML: pelos argumentos, o schtasks não inicia a tarefa na bateria."""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers><LogonTrigger><UserId>{escape(user)}</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{escape(user)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>HighestAvailable</RunLevel></Principal></Principals>
  <Settings><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><ExecutionTimeLimit>PT0S</ExecutionTimeLimit></Settings>
  <Actions Context="Author"><Exec><Command>{escape(exe)}</Command><Arguments>{escape(args)}</Arguments></Exec></Actions>
</Task>"""


def unschedule():
    _run("schtasks", "/delete", "/tn", TASK, "/f")


def restart():
    return _run("shutdown", "/r", "/t", str(REBOOT_WAIT), "/c",
                "Benchmark do WebDark: reiniciando para testar um ajuste. Salve o que estiver aberto.")


def abort_restart():
    _run("shutdown", "/a")


# ------------------------------------------------------------------ o roteiro
class Cancelled(Exception):
    pass


class Runner:
    def __init__(self, temp_fn):
        self._temp_fn = temp_fn
        self._cancel = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self.now = ""                       # o que está fazendo, para a tela

    @property
    def running(self):
        return bool(self._thread and self._thread.is_alive())

    def state(self):
        s = load()
        queue = s.get("queue") or []
        return {"phase": s.get("phase"), "running": self.running, "now": self.now, "done": len(s.get("results") or []),
                "total": len(queue), "results": s.get("results") or [], "error": s.get("error", ""),
                "waiting_reboot": bool(s.get("boot")), "failed": s.get("failed") or [], "reboots": s.get("reboots", False),
                "final_reboot": s.get("final_reboot", False)}

    def plan(self):
        c = candidates()
        return {"quick": sum(not x["reboot"] for x in c), "reboot": sum(x["reboot"] for x in c)}

    def start(self, reboots):
        with self._lock:
            if self.running or load().get("phase") == "run":
                return False
            queue = [x for x in candidates() if reboots or not x["reboot"]]
            save({"phase": "run", "queue": queue, "results": [], "i": 0, "reboots": bool(reboots), "failed": []})
            self._go(restore_point=True)
            return True

    def resume(self):
        with self._lock:
            if self.running or load().get("phase") != "run":
                return False
            self._go()
            return True

    def cancel(self):
        """Para e devolve o que estiver mudado."""
        self._cancel.set()
        abort_restart()
        if self._thread:
            self._thread.join(60)
        if load().get("phase") == "run":          # não estava rodando (teste interrompido): desfaz agora
            self._finish(load(), "cancel")

    def _go(self, restore_point=False):
        self._cancel = threading.Event()
        self._thread = threading.Thread(target=self._main, args=(restore_point,), daemon=True, name="bench")
        self._thread.start()

    def _main(self, restore_point):
        keep_awake = ctypes.windll.kernel32.SetThreadExecutionState
        keep_awake(0x80000000 | 0x00000001)          # o PC não dorme no meio
        try:
            self._steps(restore_point)
        except Cancelled:
            self._finish(load(), "cancel")
        except Exception as e:
            bugreport.log(traceback.format_exc())
            self._finish(load(), "error", str(e)[:200])
        finally:
            keep_awake(0x80000000)
            self.now = ""

    # ---- peças
    def _wait(self, secs):
        if self._cancel.wait(secs):
            raise Cancelled

    def _measure(self, label):
        self.now = f"Esfriando antes de medir: {label}"
        self._wait(COOL)
        self.now = f"Medindo: {label}"
        m = measure(self._temp_fn, self._cancel)
        if m is None:
            raise Cancelled
        return m

    def _set(self, s, item, on):
        """Muda um ajuste. O que precisa voltar é gravado antes."""
        if on != item["on0"]:
            s["changed"] = item
            save(s)
        ok, msg = set_tweak(item, on)
        if on == item["on0"]:
            if ok:
                restore_records(item)
                s["changed"] = None
            else:
                s.setdefault("failed", []).append(item["name"])
                s["changed"] = None
            save(s)
        return ok, msg

    def _finish(self, s, phase, error=""):
        item = s.get("changed")
        if item:
            self.now = f"Voltando: {item['name']}"
            self._set(s, item, item["on0"])
            s["final_reboot"] = s.get("final_reboot") or item["reboot"]
        s.update(phase=phase, error=error, boot=None)
        save(s)
        unschedule()

    # ---- o teste
    def _steps(self, restore_point):
        s = load()
        if restore_point:
            self.now = "Criando um ponto de restauração"
            ok, note = bk.create_restore_point("WebDark - antes do benchmark")
            if not ok:
                return self._finish(s, "error", f"Não consegui criar o ponto de restauração, então não mexi em nada. {note}")
        item = s.get("changed")
        if item and not s.get("boot"):                       # fechou no meio de uma medição: desfaz e refaz
            self._set(s, item, item["on0"])

        quick = [x for x in s["queue"] if not x["reboot"]]
        base = None
        while s["i"] < len(quick):
            item = quick[s["i"]]
            base = base or self._measure("como o PC está")
            ok, _msg = self._set(s, item, not item["on0"])
            if ok:
                other = self._measure(f"{item['name']} {'ligado' if not item['on0'] else 'desligado'}")
                self._set(s, item, item["on0"])
                off, on = (other, base) if item["on0"] else (base, other)
                r = result(item, off, on)
                if r["verdict"] != "igual":                  # confirma: mede o original de novo antes de acreditar
                    base = self._measure(f"confirmando {item['name']}")
                    off, on = (other, base) if item["on0"] else (base, other)
                    again = result(item, off, on)
                    r = again if again["verdict"] == r["verdict"] else dict(again, verdict="igual")
                s["results"].append(r)
            else:
                self._set(s, item, item["on0"])
                s["results"].append({"key": item["key"], "name": item["name"], "on0": item["on0"], "verdict": "falhou"})
            s["i"] += 1
            save(s)
        self._reboot_steps(s, [x for x in s["queue"] if x["reboot"]], len(quick))

    def _reboot_steps(self, s, items, done):
        if not items:
            return self._finish(s, "done")
        if s.get("boot"):                                    # voltando de um reinício
            if psutil.boot_time() <= s["boot"] + 5:          # o PC não reiniciou (cancelaram o aviso)
                return self._ask_reboot(s)
            while time.time() - psutil.boot_time() < SETTLE:
                self.now = "Esperando o Windows terminar de ligar"
                self._wait(5)
            i = s["i"] - done
            s["boot"] = None
            if s.get("stage") == "base":
                s["base"] = self._measure("como o PC está")
            else:
                item = items[i]
                m = self._measure(item["name"])
                off, on = (m, s["base"]) if item["on0"] else (s["base"], m)
                s["results"].append(result(item, off, on))
                self._set(s, item, item["on0"])
                s["i"] += 1
                i += 1
            save(s)
        elif s.get("base") is None:
            s["stage"] = "base"
            return self._ask_reboot(s)
        i = s["i"] - done
        while i < len(items):
            ok, _msg = self._set(s, items[i], not items[i]["on0"])
            if ok:
                s["stage"] = "measure"
                return self._ask_reboot(s)
            self._set(s, items[i], items[i]["on0"])
            s["results"].append({"key": items[i]["key"], "name": items[i]["name"], "on0": items[i]["on0"], "verdict": "falhou"})
            s["i"] += 1
            i += 1
        s["final_reboot"] = True                             # o último voltou, mas só vale depois de reiniciar
        self._finish(s, "done")

    def _ask_reboot(self, s):
        s["boot"] = psutil.boot_time()
        save(s)
        if not schedule() or not restart():
            raise RuntimeError("Não consegui agendar o reinício.")
        self.now = f"O PC reinicia em {REBOOT_WAIT} segundos. Salve o que estiver aberto."
        self._wait(REBOOT_WAIT + 120)
        raise RuntimeError("O PC não reiniciou.")
