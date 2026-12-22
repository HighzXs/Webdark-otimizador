"""Coleta durante o benchmark: uma leitura por segundo do processador, memória, disco e placa de vídeo, por fase
(repouso, cpu, gpu), mais quem usava o processador e a memória em cada fase. Só leitura, sem administrador.

As leituras ficam em %APPDATA%\\...\\coletas (as 10 últimas): é o material de diagnostico.py e, mais à frente, de treino.
"""
import json
import os
import shutil
import subprocess
import threading
import time

import psutil

import limite
import paths
import travadas

GPU_FIELDS = {"gpu_w": "power.draw", "gpu_w_max": "enforced.power.limit", "gpu_mhz": "clocks.sm",
              "gpu_mhz_max": "clocks.max.sm", "gpu_temp": "temperature.gpu", "gpu_use": "utilization.gpu",
              "gpu_fan": "fan.speed", "gpu_cap": "clocks_event_reasons.sw_power_cap",
              "gpu_soft_heat": "clocks_event_reasons.sw_thermal_slowdown",
              "gpu_hard_heat": "clocks_event_reasons.hw_thermal_slowdown"}


def parse_gpu(line):
    """Linha do nvidia-smi (csv,noheader,nounits) -> dict só com o que a placa informou."""
    out = {}
    for key, raw in zip(GPU_FIELDS, (x.strip() for x in line.split(","))):
        if raw in ("Active", "Not Active"):
            out[key] = raw == "Active"
        else:
            try:
                out[key] = float(raw)
            except ValueError:
                pass                                     # "[N/A]": o PC não informa
    return out


def read_gpu():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {}
    names = list(GPU_FIELDS.values())
    old = [n.replace("clocks_event_reasons", "clocks_throttle_reasons") for n in names]   # driver antigo
    for query in (names, old, names[:7]):                # um campo que o driver não conhece derruba a consulta toda
        try:
            r = subprocess.run([exe, "--query-gpu=" + ",".join(query), "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=5, creationflags=0x08000000)
        except (OSError, subprocess.SubprocessError):
            return {}
        if r.returncode == 0 and r.stdout.strip():
            return parse_gpu(r.stdout.strip().split("\n")[0])
    return {}


class Sampler:
    def __init__(self, temp_fn):
        self._temp_fn = temp_fn
        self._stop = threading.Event()
        self._thread = None
        self.samples, self.busy = [], {}
        self.phase = None
        self._mark = None

    def start(self):
        self._thread = threading.Thread(target=self._main, daemon=True, name="coleta")
        self._thread.start()

    def enter(self, phase):
        """Muda de fase e fecha a conta de quem usou o processador na anterior."""
        now, snap = time.monotonic(), travadas.snapshot()
        if self._mark:
            name, began, before = self._mark
            self.busy[name] = travadas.busiest(before, snap, now - began, skip_pids={os.getpid()})
        self.phase = phase
        self._mark = (phase, now, snap) if phase else None

    def stop(self):
        self.enter(None)
        self._stop.set()
        if self._thread:
            self._thread.join(5)

    def peak(self, phase, key):
        return max((s[key] for s in self.samples if s["phase"] == phase and s.get(key) is not None), default=0.0)

    def _main(self):
        counters = travadas._Counters()
        psutil.cpu_percent(None)
        began, n = time.monotonic(), 0
        while not self._stop.wait(1):
            phase = self.phase
            if not phase:
                continue
            try:
                c, vm = counters.read(), psutil.virtual_memory()
                sample = {"t": round(time.monotonic() - began, 1), "phase": phase, "cpu": psutil.cpu_percent(None),
                          "cpu_temp": (self._temp_fn() or {}).get("cpu"), "limit": limite.current(),
                          "perf": c.get("perf"), "disk_ms": (c.get("disk_ms") or 0) * 1000,
                          "pages_in": c.get("pages_in"), "avail_mb": vm.available >> 20, "total_mb": vm.total >> 20}
                if n % 2 == 0:
                    sample.update(read_gpu())
                n += 1
                self.samples.append(sample)
            except Exception:
                pass                                     # uma leitura perdida não pode derrubar o benchmark
        counters.close()


def save(samples, busy):
    folder = os.path.join(paths.data_dir(), "coletas")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"{int(time.time())}.json"), "w", encoding="utf-8") as f:
        json.dump({"samples": samples, "busy": busy}, f)
    for old in sorted(os.listdir(folder))[:-10]:
        os.remove(os.path.join(folder, old))
