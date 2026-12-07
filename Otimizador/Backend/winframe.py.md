---
tags: [backend]
arquivo: winframe.py
---
# winframe.py: moldura própria da janela

A janela principal não tem a barra de título do Windows (`frameless`). Este módulo, só com ctypes, faz o que a moldura fazia:

- `set_app_id()`: AppUserModelID do processo, para a barra de tarefas usar o ícone do WebDark.
- `Frame(title, min_size)`: acha o HWND pelo título (`TITLE` de [[webapi.py]], o mesmo que `single.focus_existing` usa; não mudar o título).
  - `setup(icon.ico)`: cantos arredondados (`DWMWA_WINDOW_CORNER_PREFERENCE`, só Windows 11) e `WM_SETICON` pequeno e grande.
  - `center(w, h)`: tamanho exato da janela inteira, no meio da área de trabalho do monitor.
  - `toggle_max()`: maximizar de verdade numa janela sem moldura cobriria a barra de tarefas; aqui ocupa a área de trabalho do monitor e guarda a posição de antes (cantos retos enquanto maximizada).
  - `place(x, y, w, h)` (respeita o mínimo) e `forget_max()`: usados pelas bordas de redimensionar.

Quem chama: [[webapp.py]] (`setup`, `center`) e os métodos `win_*` da [[webapi.py]]. Na interface: `.winctl`, `.grip` e `#crumb` em [[index.html]], `frameSetup()` em [[core.js]].

- `in_use()` (1.4.6): janela à vista (`IsWindowVisible` e não `IsIconic`). A atualização automática só instala quando é False.
