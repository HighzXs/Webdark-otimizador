---
tags: [backend]
arquivo: winframe.py
---
# winframe.py: moldura própria da janela

A janela principal não tem a barra de título do Windows (`frameless`). Este módulo, só com ctypes, faz o que a moldura fazia:

- `set_app_id()`: AppUserModelID do processo, para a barra de tarefas usar o ícone do WebDark.
- `fit_size(size, min_size)` (2026-12-10): antes de criar a janela, encolhe tamanho e mínimo (pixels lógicos) para caber na área de trabalho da tela principal. Notebook 1366x768 em 125% tem ~1092x582 lógicos; o mínimo 980x640 deixava a janela maior que a tela.
- `Frame(title, min_size)`: `bind(window)` dá o HWND pela própria janela do pywebview (`window.native.Handle`); sem ela, procura pelo título **só entre as janelas deste processo** (`_own_window`). Antes era `FindWindow` pelo título, guardado para sempre: ao reabrir como admin ou depois de atualizar, o processo velho com o mesmo título ainda fechando recebia os cantos, o ícone e o mover/redimensionar. O título continua sendo `TITLE` de [[webapi.py]] (o `single.focus_existing` usa).
  - `min_w/min_h` em pixels lógicos; `_min()` devolve o mínimo em pixels reais (escala da janela, `GetDpiForWindow`), sem passar da área de trabalho. `scale`: DPI/96.
  - `setup(icon.ico)`: guarda o ícone e chama `refresh()`.
  - `refresh()`: idempotente. Tira `WS_EX_LAYERED` (a janela que nasce escondida, no abrir com o Windows, passa por Opacity 0 no pywebview; o Windows 11 não arredonda janela layered), refaz os cantos (retos se maximizada) e o ícone. Chamado ao abrir, ao voltar de minimizada (`events.restored`), ao mostrar pela bandeja (`Api._show_window`) e quando a página volta a ficar visível (`Api.win_refresh`, de [[core.js]]).
  - `center(w, h)`: w x h lógicos vezes a escala da tela, no meio da área de trabalho; se não couber, 94% dela.
  - `toggle_max()`: maximizar de verdade numa janela sem moldura cobriria a barra de tarefas; aqui ocupa a área de trabalho do monitor e guarda a posição de antes (cantos retos enquanto maximizada).
  - `place(x, y, w, h)` (respeita o mínimo) e `forget_max()`: usados pelas bordas de redimensionar.

Quem chama: [[webapp.py]] (`setup`, `center`) e os métodos `win_*` da [[webapi.py]]. Na interface: `.winctl`, `.grip` e `#crumb` em [[index.html]], `frameSetup()` em [[core.js]].

- `in_use()` (1.4.6): janela à vista (`IsWindowVisible` e não `IsIconic`). A atualização automática só instala quando é False.
