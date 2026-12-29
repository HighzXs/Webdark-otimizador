---
tags: [backend]
---
# coleta.py + diagnostico.py — otimização personalizada

Rodam dentro do `famous.py` (Saúde > Benchmark). `coleta.Sampler`: 1 leitura/s por fase (repouso, cpu, gpu), nvidia-smi a cada 2 s, quem usava CPU/RAM. Guarda as 10 últimas em `coletas/` (futuro material de treino).

`diagnostico.analyze` -> achados com prova e conselho; `missing` (o que o PC não deixou medir) e `noisy` (quem disputou o processador: a corrida não serve para comparar). Ajuste suspeito: um por vez (`famous.try_off`, Api `famous_try`/`famous_revert`, `famous_trial.json`); o próximo "Pontuar" decide em `famous.settle` e religa sozinho se não ajudou.

Acesso remoto foi retirado (antivírus barrava). Configurações > Assistente de IA > Gerar logs usa `bugreport.build`, que leva em `diagnostico/` o benchmark, o diagnóstico e as 2 últimas coletas.
