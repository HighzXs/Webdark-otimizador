---
tags: [backend]
---
# score.py — nota do PC

Início (cartão no topo) e Saúde > Benchmark. Api: `score_start`, `score_state`, `score_finish`. 3D em `gpu3d.py` + `web/gpu3d.html`/`gpu.js` (processo à parte, `--gpu3d`, para usar a placa dedicada); telas em `web/pagesscore.js`.

- Partes: CPU (`bench.measure` curto), memória (`memory_speed`), disco (`disk_speed`, grava 256 MB e apaga), 3D (`gpu3d.run`).
- Pontos: média geométrica das partes sobre `REF` x 1000.
- "% otimizado": agora ÷ máximo esperado (melhor já medido, ou agora + ganhos do teste dos ajustes ainda não ligados). Com uma medição só e sem teste dos ajustes, não mostra %.

Configurações (mesmo js): Modo game, Voltar tudo (`undo.py`), Reparar/Reinstalar/Desinstalar (`Api.app_*`, só no instalado).
