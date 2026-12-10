---
tags: [backend]
arquivo: tweaks.py
---
# tweaks.py — ajustes do usuário

Ajustes de desempenho/privacidade em HKCU (sem admin, reversíveis). `class Tweak` (`is_on`, `apply`), lista em `make_tweaks`: 15 ajustes. Campos novos `screen` (`fps`, `input`, `system`, `privacy`, `storage`), `group` e `risk` (`""`/`"medio"`/`"alto"`), lidos por `tweaks_list` em [[webapi.py]].

- `regs` = `(caminho, valor, otimizado, padrão)`; padrão `None` = apagar o valor ao desfazer (`startup_delay`).
- Com `getter`/`setter`: `anim` (ctypes), `menu_delay` (`MenuShowDelay` em texto + `SystemParametersInfoW` 0x006B), `mouse_accel` (`MouseSpeed`/`Threshold1/2` em texto + `SPI_SETMOUSE`), `fso_off` (GameConfigStore, risco médio).
- Explorer: `ext`, `endtask`, `hidden`, `scrollbars` (grupo "Explorer e barra de tarefas").

Para criar um ajuste novo: adicione um `Tweak` em `make_tweaks` com `screen` e `group`. Ajustes que precisam de admin ficam em [[regtweaks.py]] e [[system.py]].
- `bg` (apps em segundo plano) passou a `risk="medio"` em 2026-12-10: corta notificações de apps da Store, então saiu do "Otimizar tudo".
