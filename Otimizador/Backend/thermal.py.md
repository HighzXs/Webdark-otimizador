---
tags: [backend, temperatura]
arquivo: thermal.py
---
# thermal.py — vigia de temperatura

Lê sensores, avisa e baixa o clock da CPU (via [[cpu.py]]) antes de esquentar demais.

- **Curva**: lista `[°C, % clock máx]`. `DEFAULT_CURVE`, perfis `CURVE_MODES` (`gamer`, `careful`, `very`), `make_curve`, `curve_target`, `valid_curve`, `guess_tjmax`.
- **Config**: `class Config` (`limit`, `crit`), `load_config`, `save_config` → `%APPDATA%\FaxinaVarzea\settings.json` (`app_dir`).
- **Sensor**: `class Sensor` (`start`, `stop`, `get`). Desde 2026-12-10 é uma thread Python que a cada 2 s lê PDH (`\Thermal Zone Information(*)\High Precision Temperature`, `\Processor Information(_Total)\Processor Frequency`, `% Processor Performance`, `% Processor Utility`, com `PDH_FMT_NOCAP100`) e a GPU pela NVML. Se o PDH não abrir (ex.: contadores desligados pelo ajuste `perf_counters`), cai no plano B: o PowerShell antigo `SENSOR_SCRIPT`, lido com `parse_line`.
- **Nvml / `NVML`**: temperatura da GPU NVIDIA pela `nvml.dll` via ctypes (System32 ou `NVIDIA Corporation\NVSMI`, caminho completo), inicializada uma vez; pega a GPU mais quente. Sem NVML, o `Sensor` usa `nvidia-smi` no máximo a cada 10 s.
- **QuickTemp** (1.4.6): temperatura leve para o histórico de uso. Usa o `Sensor` se estiver rodando; senão CPU pelo contador PDH `\Thermal Zone Information(*)\High Precision Temperature` (`AddEnglishCounter`, funciona em Windows em português) e GPU pela NVML (ou `nvidia-smi` no máximo a cada 5 min, se não houver NVML).
- **Guard**: `class Guard` (`level`, `target`, `tick`, `restore`, `recover`). Estados: `NOSENSOR`, `OK`, `WARN`, `HOT`, `CRIT` (`RANK`). `recover` desfaz limite de clock que ficou de uma sessão anterior.
- **Log**: `log_event`, `recent_events`, `hot_events_last_days`.

Loop: `Api._guard_loop` em [[webapi.py]]. Tela: Segurança em [[Saúde]]. Overlay: [[Utilitários]].
