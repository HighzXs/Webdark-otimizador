---
tags: [backend]
arquivo: bgcalm.py
---
# bgcalm.py: segurar apps pesados durante o jogo

Estilo ProBalance (Process Lasso). Usado pelo [[gamemode.py]] com o extra `calm` ligado (começa desligado).

- `pick(rows, hits, game_dir, skip_pids, protected, held)`: função pura. Candidato = prioridade normal, fora da pasta do jogo, não protegido, acima de `HOG_PCT` (15% de um núcleo) por `HITS` (2) leituras seguidas.
- `BgCalm.tick(game_pid, game_exe, skip_pids)`: lê CPU por processo (delta de `cpu_times`), pula o WebDark e filhos, o jogo e filhos, e segura até `MAX_HELD` (8) em `BELOW_NORMAL`. Grava o registro (`save`) antes de mexer.
- `restore()`: devolve a prioridade de quem ainda é o mesmo processo e ainda está abaixo do normal. `undo_one(pid, rec)` é usado no `_recover` do Modo game.
- Custo: `process_iter` só com nome, hora de criação e tempo de CPU; `exe` e `nice` só de quem passou de 15%.
- Proteção padrão (`_default_protected`): `RECORDERS` (OBS, Streamlabs, Medal, ShadowPlay, Game Bar…: abaixo do normal derruba quadros da gravação), `usage.PROTECTED`/`PROTECTED_PARTS` (antivírus, anti-cheat, drivers) e tudo na pasta do Windows.
