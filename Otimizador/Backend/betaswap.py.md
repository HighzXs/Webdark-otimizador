---
tags: [backend]
arquivo: betaswap.py
---
# Versão beta (betaswap.py, paths.py, version.BETA)

`version.BETA = True`: dados em `%APPDATA%\FaxinaVarzea-beta` (paths.py), mutex próprio (single.py), sem instalar, sem atualizar e sem abrir com o Windows. Na abertura `take_over()` fecha o WebDark normal (pergunta se ele não sair sozinho; não encerra com registro pendente no gamemode.json). Na saída `hand_back()` reabre o normal (o instalado pela tarefa agendada, já como administrador: `installer.start_by_task`). WebDarks normais a partir desta versão usam `yield_when_beta`.

**Antes de lançar uma versão normal: pôr `BETA = False`.**

Gerar: o comando do build_webdark.bat com `--name WebDark-Beta --distpath dist\beta`.
