---
tags: [backend, atualizacao]
arquivo: updater.py
---
# updater.py — atualização automática

GitHub Releases de `REPO` ([[Build e release]]). `check()` → `Update` (versão, notas, url) ou nada. `download(up, progress, pace=None)` baixa o .exe (`pace()` depois de cada 64 KB é o freio da atualização automática), `_trusted(url)` só aceita github.com / githubusercontent.com. `can_self_update()`, `apply(new_path, args="", restart=True, sha256="")` troca o executável e reabre com `args` (ou só troca, com `restart=False`). `load()` → 0/1/2 (CPU ≥ 40/70 %, RAM ≥ 85/92 %), `pace()` dorme 0 / 0,1 / 0,5 s por pedaço. `idle_seconds()` = tempo sem mouse/teclado (`GetLastInputInfo`).

## Qual arquivo (2026-12-23)
- .exe único: `check` pega o `.exe` do lançamento. Instalado em pasta: pega o `WebDark.zip` ([[pacote.py]]). Lançamento sem o arquivo certo: avisa da versão e a tela oferece a página de download.
- No .zip, `apply` copia para `WebDark.exe.zip.new` na pasta do programa, confere o SHA-256 **ali** (no %TEMP% alguém poderia trocar depois), abre a pasta nova ao lado e segue como abaixo com o .exe pequeno.

## Troca atômica (2026-12-10)
- `apply` confere o SHA-256 de novo (o arquivo pode ter ficado horas no %TEMP%) e copia para `WebDark.exe.new` **na pasta do .exe** (herda a ACL da pasta). Erro aqui levanta exceção sem mexer em nada.
- O `WebDark.exe.atualizar.bat` fica na pasta do programa (roda como administrador: na temporária qualquer programa trocaria o script). Ele só faz `move /y` do `.new` por cima do .exe (renomear no mesmo disco, atômico): desligar o PC no meio deixa o .exe velho inteiro.
- Se a troca falhar em ~40 s, apaga o `.new` e reabre o .exe antigo mesmo assim (antes o app sumia até o próximo login). No fim apaga a pasta temporária.

## Validação e sobras (2026-12-10, correções do teste do PR 2)
- `valid_exe(path)`: tamanho ≥ 1 MB, cabeçalho `MZ`, assinatura `PE\0\0` onde o MZ aponta, máquina x86/x64/ARM64, marcado como executável e não DLL. Roda no `download` e no `apply` (no arquivo baixado e de novo no `.new` copiado, junto com o SHA-256).
- Sem `digest` no asset do GitHub não instala: `download` e `apply` recusam, e `webapi._self_ok` faz a tela oferecer a página de download.
- O `.bat` só faz o `move` se o `.new` ainda existir com o tamanho esperado; se não der, tenta apagar o `.new` por ~10 s (antivírus segura o arquivo).
- `cleanup()` (primeira checagem, em `webapi.update_check`): apaga `WebDark.exe.new` que sobrou e pastas `WebDark-update-*` com mais de 1 dia no %TEMP%.
- `discard(path)`: apaga o .exe baixado e a pasta dele; usado quando o download cai no meio, quando a conferência falha e quando o `apply` falha (`webapi._apply_update`).
- `can_write_exe_dir()`: se a pasta do .exe não aceita escrita, nem baixa (abre a página de download).
- `webapi._apply_update` faz um `apply` por vez (trava `_upd_lock`, marca `_upd_applied` antes); se falhar, desmarca e apaga o arquivo baixado.

## Permissões (bug corrigido em 2026-11-02)
- `download` **não** usa `tempfile.mkdtemp`: no Python 3.13+ ele cria a pasta com ACL só para SISTEMA/Administradores/dono. O .exe baixado pelo app elevado herdava isso, e o Explorer sem admin dava "O Windows não pode acessar o dispositivo, caminho ou arquivo especificado".
- O .exe novo nunca é movido da pasta temporária (levaria a ACL dela): desde 2026-12-10 é copiado para `WebDark.exe.new` na pasta do .exe e só esse é movido.
- Conserto de um .exe já estragado: `icacls "<caminho>\WebDark.exe" /reset` num terminal como administrador.
