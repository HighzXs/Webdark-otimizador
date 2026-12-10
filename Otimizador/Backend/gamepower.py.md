---
tags: [backend]
arquivo: gamepower.py
---
# gamepower.py: energia de jogo

Plano de desempenho só enquanto o jogo está aberto. Usado pelo [[gamemode.py]] (`_extras`).

- `apply(laptop)`: PC de mesa troca o plano para Desempenho máximo (se existir) ou Alto desempenho. Notebook, ou PC sem esses planos, no plano Equilibrado: modo de energia "Melhor desempenho" (overlay do Windows 10/11, `PowerSetActiveOverlayScheme`). Já em plano de desempenho: não faz nada. Devolve `{"kind": "plan"|"overlay", "old", "new"}` ou None.
- `undo(rec)`: volta ao `old` só se ainda estiver o `new` (se a pessoa trocou no meio do jogo, fica a escolha dela).
- Tudo por `powrprof.dll` com ctypes: sem PowerShell, sem powercfg, sem administrador.
- `name(rec)`: nome mostrado na tela ("Alto desempenho" etc.).
