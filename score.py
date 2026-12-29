"""Nota do PC: processador, memória, disco (aqui) e gráfico 3D (WebGL numa janela à parte, gpu3d.py).

"Quanto está otimizado" = nota de agora ÷ o máximo que este PC deve dar: o maior entre a melhor nota já medida aqui e a
de agora somada ao que o teste dos ajustes (bench.py) mostrou que ainda falta ligar. Sem nenhum dos dois, não há
porcentagem: uma medição sozinha não diz nada sobre otimização.
"""
import ctypes
import json
import math
import os
import tempfile
import threading
import time

import bench
import gpu3d
import paths

# quanto vale 1000 pontos em cada parte (um notebook i7-9750H com GTX 1650 fica por aí)
REF = {"cpu": 2200.0, "mem": 12000.0, "disk": 300.0, "gpu": 850.0}
NOISE = 0.03                       # diferença menor que isso é a mesma nota


def memory_speed(cancel, seconds=4):
    """MB/s copiando blocos de 64 MB em 4 threads (o memmove solta o GIL)."""
    size, n = 64 << 20, 4
    stop, counts = threading.Event(), [0] * n

    def work(i):
        a, b = ctypes.create_string_buffer(size), ctypes.create_string_buffer(size)
        while not stop.is_set():
            ctypes.memmove(b, a, size)
            counts[i] += 1

    threads = [threading.Thread(target=work, args=(i,), daemon=True) for i in range(n)]
    for t in threads:
        t.start()
    time.sleep(0.5)
    base, start = sum(counts), time.perf_counter()
    cancel.wait(seconds)
    speed = (sum(counts) - base) * (size >> 20) / (time.perf_counter() - start)
    stop.set()
    for t in threads:
        t.join(2)
    return round(speed, 1)


def disk_speed(folder=None, size_mb=256):
    """MB/s de gravação, com o arquivo forçado para o disco. Apaga o arquivo no fim."""
    block = os.urandom(4 << 20)
    fd, path = tempfile.mkstemp(prefix="webdark-teste-", dir=folder)
    try:
        start = time.perf_counter()
        with os.fdopen(fd, "wb", buffering=0) as f:
            for _ in range(size_mb // 4):
                f.write(block)
            os.fsync(f.fileno())
        return round(size_mb / (time.perf_counter() - start), 1)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def points(parts):
    """Média geométrica das partes medidas, em pontos."""
    ratios = [parts[k] / REF[k] for k in REF if parts.get(k)]
    return round(1000 * math.prod(ratios) ** (1 / len(ratios))) if ratios else 0


def against(best, parts):
    """Quanto de `best` as partes de agora alcançam (só as que existem nos dois)."""
    ratios = [parts[k] / best[k] for k in REF if parts.get(k) and best.get(k)]
    return math.prod(ratios) ** (1 / len(ratios)) if ratios else 1.0


def missing(results, state_of):
    """Ganho que o teste dos ajustes achou e ainda não está ligado. state_of(chave) -> True/False/None."""
    total = 0.0
    for r in results:
        want = {"melhorou": True, "piorou": False}.get(r.get("verdict"))
        if want is None or state_of(r["key"]) in (None, want):
            continue
        speed = r.get("speed", 0) if want else -r.get("speed", 0)
        total += max(speed, 2.0) / 100            # melhorou só em calor ou travada: vale 2%
    return min(total, 1.0)


def percent(data, gap, tested):
    """-> int 0..100 ou None."""
    last = data.get("last")
    if not last or (data.get("runs", 0) < 2 and not tested):
        return None
    ratio = against(data.get("best") or {}, last)
    if ratio >= 1 - NOISE:
        ratio = 1.0
    return round(100 * ratio / (1 + gap))


def _file():
    return os.path.join(paths.data_dir(), "score.json")


def load():
    try:
        with open(_file(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_run(parts, renderer=""):
    data = load()
    best = data.get("best") or {}
    for k in REF:
        if parts.get(k):
            best[k] = max(best.get(k, 0), parts[k])
    data.update(last=parts, best=best, runs=data.get("runs", 0) + 1, t=time.time(), renderer=str(renderer)[:120])
    with open(_file(), "w", encoding="utf-8") as f:
        json.dump(data, f)
    return data


class Runner:
    """Mede tudo em segundo plano; a tela chama Api.score_finish() no fim para gravar."""

    def __init__(self, temp_fn):
        self._temp_fn = temp_fn
        self._cancel = threading.Event()
        self._thread = None
        self.now, self.parts, self.error, self.renderer = "", {}, "", ""

    @property
    def running(self):
        return bool(self._thread and self._thread.is_alive())

    def start(self):
        if self.running:
            return
        self._cancel = threading.Event()
        self.parts, self.error, self.now = {}, "", "Processador"
        self._thread = threading.Thread(target=self._main, daemon=True, name="score")
        self._thread.start()

    def _main(self):
        try:
            m = bench.measure(self._temp_fn, self._cancel, warmup=3, seconds=12)
            if m is None:
                return
            self.parts["cpu"] = m["speed"]
            self.now = "Memória"
            self.parts["mem"] = memory_speed(self._cancel)
            self.now = "Disco"
            self.parts["disk"] = disk_speed()
            self.now = "Gráfico 3D"
            g = gpu3d.run()
            if g.get("fps"):                     # sem resultado: a nota sai sem o 3D
                self.parts["gpu"], self.renderer = float(g["fps"]), g.get("gpu", "")
        except Exception as e:
            self.error = str(e)[:200]
        finally:
            try:                                  # grava aqui: a tela pode ter trocado de aba
                if not self._cancel.is_set() and {"cpu", "mem", "disk"} <= self.parts.keys():
                    save_run(dict(self.parts), self.renderer)
            except OSError as e:
                self.error = str(e)[:200]
            self.now = ""
