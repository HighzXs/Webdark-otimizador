---
tags: [backend, atualizacao]
arquivo: updater.py
---
# updater.py — atualização automática

GitHub Releases de `REPO` ([[Build e release]]). `check()` → `Update` (versão, notas, url) ou nada. `download(up, progress, pace=None)` baixa o .exe (`pace()` depois de cada 64 KB é o freio da atualização automática), `_trusted(url)` só aceita github.com / githubusercontent.com. `can_self_update()`, `apply(new_path, args="", restart=True, sha256="")` troca o executável e reabre com `args` (ou só troca, com `restart=False`). `load()` → 0/1/2 (CPU ≥ 40/70 %, RAM ≥ 85/92 %), `pace()` dorme 0 / 0,1 / 0,5 s por pedaço. `idle_seconds()` = tempo sem mouse/teclado (`GetLastInputInfo`).

## Troca atômica (2026-12-10)
- `apply` confere o SHA-256 de novo (o arquivo pode ter ficado horas no %TEMP%) e copia para `WebDark.exe.new` **na pasta do .exe** (herda a ACL da pasta). Erro aqui levanta exceção sem mexer em nada.
- O `atualizar.bat` só faz `move /y` do `.new` por cima do .exe (renomear no mesmo disco, atômico): desligar o PC no meio deixa o .exe velho inteiro.
- Se a troca falhar em ~40 s, apaga o `.new` e reabre o .exe antigo mesmo assim (antes o app sumia até o próximo login). No fim apaga a pasta temporária.

## Permissões (bug corrigido em 2026-11-02)
- `download` **não** usa `tempfile.mkdtemp`: no Python 3.13+ ele cria a pasta com ACL só para SISTEMA/Administradores/dono. O .exe baixado pelo app elevado herdava isso, e o Explorer sem admin dava "O Windows não pode acessar o dispositivo, caminho ou arquivo especificado".
- O .exe novo nunca é movido da pasta temporária (levaria a ACL dela): desde 2026-12-10 é copiado para `WebDark.exe.new` na pasta do .exe e só esse é movido.
- Conserto de um .exe já estragado: `icacls "<caminho>\WebDark.exe" /reset` num terminal como administrador.
