---
tags: [backend]
arquivo: bugreport.py
---
# bugreport.py: relatório de bug

Botão **Reportar bug** em [[Configurações]] (grupo Problemas). Junta um `WebDark-relatorio-AAAAMMDD-HHMMSS.zip` na Área de Trabalho, seleciona no Explorer e oferece abrir o Discord (`DISCORD`) para o usuário abrir um ticket e mandar. Nada é enviado sozinho. Métodos da Api: `bug_report`, `bug_discord`, `bug_jslog` ([[webapi.py]]).

- **Vai**: `info.txt` (versões, CPU, GPU, RAM, monitores, estado da dock e se as janelas dela estão fora de captura), `travamentos.txt` (Visualizador de Eventos, só WebDark e dock), `erros.log`, `thermal.log`, ajustes do WebDark e da dock, log da dock.
- **Não vai**: `usage.json`, chaves `rec_*` das preferências, `pinned.txt`, `launches.txt`. `clean()` troca nome de usuário, SID e nome do PC.
- **erros.log** (`%APPDATA%\FaxinaVarzea`): `install_hooks()` (webapp) pega exceções soltas; `Api._thread` e a tela (`core.js`, `error`/`unhandledrejection`) também gravam. Até ~200 KB.
