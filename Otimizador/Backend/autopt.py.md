---
tags: [backend]
arquivo: autopt.py
---
# autopt.py: otimizar ao abrir o jogo

[[gamemode.py]] chama `Api._auto_game` uma vez por jogo confirmado. `mode()`: "auto" (ligado ou perfil Agressivo, com algo liberado), "ask" (pop-up, só com o jogo aberto há menos de 2 min) ou nada. Candidatos: [[usage.py]] `closable_now` (som e VPN ligada ficam de fora). `rank()` usa o [[modelo.py]]; `apply()` fecha os liberados até 20% de RAM livre. Fecha e reabre pelo `Quiet.close_one`/`reopen_only` de gamequiet.py. O que volta sozinho perde nota (`autopt.kept`).

Preferências `autopt`: `auto`, `allow`, `kept`. Api: `ao_state`, `ao_set`, `ao_remove`, `ao_preview`. Tela: [[Modo game]] (seção "Ao abrir um jogo"). Pop-up: popup.py (janela própria, sem foco).
