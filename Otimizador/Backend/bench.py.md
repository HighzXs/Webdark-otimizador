---
tags: [backend]
---
# bench.py — benchmark ajuste por ajuste

Tela: Saúde > Benchmark (`web/pagesbench.js`). Api: `bench_state`, `bench_plan`, `bench_start`, `bench_resume`, `bench_cancel`.

| Parte | Onde |
|---|---|
| O que entra | `candidates`: ajustes de sistema sem risco que existem no PC. Com risco nunca |
| Medição | `measure`: SHA-256 em todas as threads, 15 s de aquecimento + 60 s; velocidade, temperatura, limite, paradas. Corta com média de 10 s em 95 °C |
| Veredito | `judge`: 5% de velocidade, 4 °C ou 2 paradas; diferença só vale se repetir (mede o original de novo) |
| Segurança | ponto de restauração antes; `bench.json` grava o que mudou antes de mudar; `cancel` desfaz |
| Reinício | tarefa agendada `WebDarkBenchmark` (maior privilégio, no login) abre com `--bench`; `shutdown /r /t 60`; a tarefa sai no fim |

Decidido em 2026-12-21: ajuste por ajuste, com os que pedem reiniciar, sem os de risco; só aplica o que a pessoa aceitar. Não força a placa de vídeo.
