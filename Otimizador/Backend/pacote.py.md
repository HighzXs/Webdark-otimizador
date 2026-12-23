---
tags: [backend, instalacao, atualizacao]
arquivo: pacote.py
---
# pacote.py — o WebDark instalado em pasta

O .exe único se descompacta em `%TEMP%\_MEI…` a cada abertura, e ali qualquer programa da pessoa escreve. O instalado abre no login como administrador, então não pode passar por lá.

Instalado: `WebDark.exe` pequeno + `app-<versão>\` ao lado (`FOLDER`, igual ao `contents_directory` do `WebDark.spec`). O .exe sabe o nome da pasta dele, então atualizar é gravar a pasta nova ao lado, com o programa aberto, e trocar só o .exe no fim. Falhou no meio: vale o par antigo, inteiro.

| Função | O que faz |
|---|---|
| `in_folder()` | esta cópia roda em pasta? (o .exe único, a beta e o código-fonte: não) |
| `install_files(home)` | no .exe único: grava a pasta da versão e devolve o .exe pequeno (`INNER_EXE`), que o [[installer.py]] põe no lugar por último |
| `valid_zip` / `unpack(zip, home, exe_name, valid_exe)` | atualização ([[updater.py]]): só aceita `WebDark.exe` e uma pasta `app-…`; arquivo igual não é regravado (reinstalar com o app aberto) |
| `clean(home)` | 20 s depois de abrir: apaga as pastas de outras versões |

Testes: `tests/test_pacote.py`.
