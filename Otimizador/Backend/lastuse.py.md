---
tags: [backend, apps]
arquivo: lastuse.py
---
# lastuse.py — quando cada programa foi usado pela última vez

Aba Apps > Sem uso ([[Apps]]), Api `progs_idle_scan` ([[webapi.py]]), evento `idle:list`. Só leitura.

- `scan(programs, last_focus, now)` → `{"items": [{"i", "last", "days", "installed_days"}], "prefetch": bool}`; `i` é a posição na lista de `backend.list_programs()` ([[backend.py]]; `Program.icon` e `Program.installed` vieram para isso).
- Pistas, fica a mais recente: `userassist()` (HKCU `Explorer\UserAssist\{GUID}\Count`, nome em ROT13, FILETIME no byte 60, GUIDs de pasta conhecida trocados pelo caminho), `prefetch()` (`C:\Windows\Prefetch\NOME.EXE-HASH.pf`, data do arquivo; só abre como admin), `last_focus` do [[usage.py]] e processo aberto agora.
- `folder_of(prog)`: `InstallLocation` ou pasta do `.exe` do `DisplayIcon` (pastas do Windows não valem). `_exes(folder)` lista os .exe até 2 níveis, menos os genéricos (`_GENERIC`: instalador, atualizador, desinstalador...). `_icon_exe` também é usado por `mem_alternatives`.
- `is_dependency(name)`: runtimes, SDKs, drivers, antivírus e Office ficam de fora (`_DEPENDENCY`).
- `IDLE_DAYS` = 60: a Api lista quem está parado há mais que isso, ou nunca visto e instalado há 60+ dias (ou sem data).
