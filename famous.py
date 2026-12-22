"""Benchmarks conhecidos: Cinebench R23 (processador) e FurMark 2 (placa de vídeo).

Instalados pelo winget só quando a pessoa pede. Servem para conferir se a pontuação subiu depois dos ajustes e, no modo
estresse (10 min cada), para achar quando o desempenho começa a cair.
"""
import csv
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time

import psutil

import bench
import coleta
import diagnostico
import paths
import undo

APPS = {"cinebench": ("Maxon.CinebenchR23", "Cinebench.exe"),
        "furmark": ("Geeks3D.FurMark.2", os.path.join("FurMark_win64", "furmark.exe"))}
IDLE = 15                          # s parado antes dos testes, para ver o que já pesa sozinho
STRESS = 600                       # s de cada teste no modo estresse
DROP = 0.05                        # queda que conta como perda de desempenho
NO_WINDOW = 0x08000000


def find(name):
    ident, exe = APPS[name]
    for base in (os.environ.get("LOCALAPPDATA"), os.environ.get("ProgramFiles")):
        if base:
            sub = "Microsoft\\WinGet\\Packages" if base == os.environ.get("LOCALAPPDATA") else "WinGet\\Packages"
            hits = glob.glob(os.path.join(base, sub, ident + "_*", exe))
            if hits:
                return hits[0]
    return None


def cinebench_score(text):
    found = re.findall(r"^CB ([\d.]+)", text, re.M)
    return round(float(found[-1])) if found else None


def furmark_score(text):
    found = re.search(r"- SCORE\s*:\s*(\d+)", text)
    return int(found.group(1)) if found else None


def drop_at(points):
    """points = [(segundos, valor)]. -> (queda 0..1 do fim contra o melhor trecho, segundo em que caiu ou None)."""
    windows = {}
    for t, v in points:
        if t >= 10:                                  # os primeiros segundos são o teste entrando em ritmo
            windows.setdefault(int(t // 30), []).append(v)
    means = [(k * 30, sum(v) / len(v)) for k, v in sorted(windows.items())]
    if len(means) < 2:
        return 0.0, None
    best = max(m for _, m in means)
    drop = max(0.0, 1 - means[-1][1] / best) if best else 0.0
    peak = next(i for i, (_, m) in enumerate(means) if m == best)
    when = next((t for t, m in means[peak + 1:] if m < best * (1 - DROP)), None)
    return round(drop, 3), when


def gpu_log(path):
    """Do CSV do FurMark: a placa que trabalhou -> {"fps": [(s, fps)], "temp": máx, "clock": [(s, MHz)]}."""
    cards = {}
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            for row in csv.DictReader(f, skipinitialspace=True):
                cards.setdefault(row["gpu_name"], []).append(
                    (float(row["time"]), float(row["fps"]), float(row["gpu_temp"]), float(row["gpu_usage"]), float(row["gpu_core_clock"])))
    except (OSError, KeyError, ValueError, TypeError):
        return None
    if not cards:
        return None
    rows = max(cards.values(), key=lambda r: sum(x[3] for x in r))
    return {"fps": [(t, fps) for t, fps, _, _, _ in rows if fps > 0], "temp": max(x[2] for x in rows),
            "clock": [(t, c) for t, _, _, _, c in rows if c > 0]}


def _file():
    return os.path.join(paths.data_dir(), "famous.json")


def history():
    try:
        with open(_file(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save(run):
    with open(_file(), "w", encoding="utf-8") as f:
        json.dump((history() + [run])[-20:], f)


def decide(base, run):
    """O ajuste desligado só fica desligado se ajudou: nota 3% acima ou 4 °C a menos, sem nenhuma nota cair 3%."""
    scores = [(run[k] - base[k]) / base[k] for k in ("cpu", "gpu") if base.get(k) and run.get(k)]
    cooler = [base[k] - run[k] for k in ("cpu_temp", "gpu_temp") if base.get(k) and run.get(k)]
    if not scores or min(scores) <= -0.03:
        return "revert"
    return "keep" if max(scores) >= 0.03 or max(cooler, default=0) >= 4 else "revert"


def _trial_file():
    return os.path.join(paths.data_dir(), "famous_trial.json")


def trial():
    try:
        with open(_trial_file(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _set_trial(data):
    if data is None:
        try:
            os.remove(_trial_file())
        except OSError:
            pass
        return
    with open(_trial_file(), "w", encoding="utf-8") as f:
        json.dump(data, f)


def try_off(key):
    """Desliga UM ajuste para o próximo "Pontuar" decidir. O estado é gravado antes de mexer. -> (ok, mensagem)"""
    if trial():
        return False, "Já há um ajuste em teste. Aperte Pontuar ou volte ele."
    last = next((r for r in reversed(history()) if not r.get("stress")), None)
    if not last or last.get("noisy"):
        return False, "Antes, aperte Pontuar com os programas fechados: preciso de uma nota boa para comparar."
    item = next((x for x in bench.candidates() if x["key"] == key), None)
    if not item or not item["on0"]:
        return False, "Esse ajuste não está ligado."
    _set_trial({"item": item, "base": last, "t": time.time()})
    ok, msg = bench.set_tweak(item, False)
    if not ok:
        _set_trial(None)
        return False, msg or "Não consegui desligar."
    undo.mark(key, False)
    return True, "Desligado. " + ("Reinicie o PC e aperte Pontuar." if item["reboot"] else "Agora aperte Pontuar.")


def revert():
    """Religa o ajuste em teste. -> (ok, mensagem)"""
    data = trial()
    if not data:
        return False, "Nenhum ajuste em teste."
    ok, msg = bench.set_tweak(data["item"], True)
    if not ok:
        return False, msg or "Não consegui religar."
    bench.restore_records(data["item"])
    _set_trial(None)
    return True, "Religado." + (" Reinicie o PC para valer." if data["item"]["reboot"] else "")


def settle(run):
    """Depois de uma pontuação: decide o ajuste em teste. -> frase para a tela, ou None se ainda não dá."""
    data = trial()
    if not data or run.get("stress"):
        return None
    name = data["item"]["name"]
    if run.get("noisy"):
        return f"“{name}” continua em teste: feche os programas e pontue de novo."
    if data["item"]["reboot"] and psutil.boot_time() < data["t"]:
        return f"“{name}” continua em teste: reinicie o PC e pontue de novo."
    if decide(data["base"], run) == "keep":
        _set_trial(None)
        return f"Desligar “{name}” ajudou neste PC: ficou desligado."
    ok, msg = revert()
    return f"Desligar “{name}” não ajudou. {msg}" if ok else f"“{name}” não ajudou, mas não consegui religar: {msg}"


class Runner:
    def __init__(self, temp_fn, heat_on=lambda: []):
        self._temp_fn, self._heat_on = temp_fn, heat_on
        self._cancel = threading.Event()
        self._thread = None
        self._proc = None
        self.now, self.error = "", ""

    @property
    def running(self):
        return bool(self._thread and self._thread.is_alive())

    def state(self):
        return {"running": self.running, "now": self.now, "error": self.error,
                "installed": all(find(n) for n in APPS), "history": history(),
                "trial": (trial() or {}).get("item", {}).get("name")}

    def _start(self, target, *args):
        if self.running:
            return
        self._cancel = threading.Event()
        self.error, self.now = "", "Começando"
        self._thread = threading.Thread(target=self._guard, args=(target, *args), daemon=True, name="famous")
        self._thread.start()

    def _guard(self, target, *args):
        try:
            target(*args)
        except Exception as e:
            self.error = str(e)[:300]
        finally:
            self.now = ""

    def install(self):
        self._start(self._install)

    def start(self, stress):
        self._start(self._run, bool(stress))

    def cancel(self):
        self._cancel.set()
        proc = self._proc
        if proc and proc.poll() is None:
            proc.kill()                              # só o processo que o WebDark abriu

    def _install(self):
        winget = shutil.which("winget")
        if not winget:
            raise RuntimeError("Este Windows não tem o winget. Instale o “Instalador de Aplicativo” pela Microsoft Store.")
        for name, (ident, _) in APPS.items():
            if find(name):
                continue
            self.now = f"Baixando {'Cinebench R23' if name == 'cinebench' else 'FurMark 2'}"
            self._call([winget, "install", "--id", ident, "-e", "--accept-package-agreements",
                        "--accept-source-agreements", "--disable-interactivity"], None, NO_WINDOW, 1800)
            if self._cancel.is_set():
                return
            if not find(name):
                raise RuntimeError(f"O winget não instalou {ident}. Confira a internet e tente de novo.")

    def _call(self, cmd, cwd, flags, timeout):
        """Roda até o fim (ou cancelar). -> saída."""
        with tempfile.TemporaryFile() as out:
            self._proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                          creationflags=flags)
            end = time.monotonic() + timeout
            while self._proc.poll() is None:
                if self._cancel.wait(2) or time.monotonic() > end:
                    self._proc.kill()
                    self._proc.wait(10)
                    break
            out.seek(0)
            return out.read().decode("utf-8", "replace")

    def _run(self, stress):
        cine, fur = find("cinebench"), find("furmark")
        if not (cine and fur):
            raise RuntimeError("Instale os benchmarks primeiro.")
        sampler = coleta.Sampler(self._temp_fn)
        sampler.start()
        try:
            self._measure(cine, fur, stress, sampler)
        finally:
            sampler.stop()

    def _measure(self, cine, fur, stress, sampler):
        run = {"t": time.time(), "stress": stress}
        sampler.enter("repouso")
        self.now = "Vendo o PC parado (15 s)"
        if self._cancel.wait(IDLE):
            return
        sampler.enter("cpu")
        laps, began = [], time.monotonic()
        while True:
            self.now = f"Cinebench, volta {len(laps) + 1}" + (" (10 minutos no total)" if stress else " (uns 3 minutos)")
            text = self._call([cine, "g_CinebenchCpuXTest=true", "g_CinebenchMinimumTestDuration=1",
                                     "g_acceptDisclaimer=true"], os.path.dirname(cine), NO_WINDOW, 900)
            if self._cancel.is_set():
                return
            score = cinebench_score(text)
            if score is None:
                raise RuntimeError("O Cinebench não devolveu pontuação.")
            laps.append(score)
            if not stress or time.monotonic() - began >= STRESS:
                break
        run.update(cpu=laps[0] if not stress else max(laps), cpu_laps=laps, cpu_temp=round(sampler.peak("cpu", "cpu_temp"), 1),
                   cpu_drop=round(max(0.0, 1 - laps[-1] / max(laps)), 3))

        seconds = STRESS if stress else 60
        self.now = f"FurMark na placa de vídeo ({'10 minutos' if stress else '1 minuto'})"
        log = os.path.join(tempfile.gettempdir(), f"webdark-furmark-{os.getpid()}.csv")
        sampler.enter("gpu")
        text = self._call([fur, "--demo", "furmark-gl", "--benchmark", "--width", "1280", "--height", "720",
                              "--duration-ms", str(seconds * 1000), "--max-time", str(seconds), "--hpgfx", "1",
                              "--no-score-box", "--log-gpu-data", "--log-gpu-data-filename", log],
                             os.path.dirname(fur), NO_WINDOW, seconds + 180)
        data = gpu_log(log)
        try:
            os.remove(log)
        except OSError:
            pass
        if self._cancel.is_set():
            return
        score = furmark_score(text)
        if score is None:
            raise RuntimeError("O FurMark não devolveu pontuação (a janela foi fechada?).")
        run["gpu"] = score
        if data:
            drop, when = drop_at(data["fps"])
            run.update(gpu_temp=data["temp"], gpu_drop=drop, gpu_drop_at=when)
        sampler.enter(None)
        run["achados"] = diagnostico.analyze(sampler.samples, sampler.busy, self._heat_on())
        run["noisy"] = diagnostico.noisy(sampler.busy)
        run["missing"] = diagnostico.missing(sampler.samples)
        run["trial"] = settle(run)
        coleta.save(sampler.samples, sampler.busy)
        _save(run)
