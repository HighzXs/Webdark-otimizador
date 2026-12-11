---
tags: [tela, grupo]
id: space
js: [web/pages.js, web/pages3.js, web/pages6.js]
---
# Limpeza (`Pages.space`)

Grupo montado em `web/pages6.js`. Abas:

| Aba (id) | Objeto JS | Arquivo | Api ([[webapi.py]]) | Python | Eventos |
|---|---|---|---|---|---|
| Limpeza (`clean`) | `Pages.clean` | pages3.js | `clean_list`, `clean_run`, `extras_info`, `hibernate_off`, `open_cleanmgr`, `dism_cleanup` | [[backend.py]]: `make_cleaners`, `measure`, `run_cleaner`, `hibernate_off`, `component_cleanup`, `open_windows_cleanmgr` | `cl:*` |
| Pastas (`dirs`) | `SpaceTabs.dirs` | pages3.js | `dirs_scan`, `reveal` | `backend.scan_children` | `dirs:list` |
| Arquivos grandes (`files`) | `SpaceTabs.files` | pages.js | `scan_files`, `cancel_scan`, `trash`, `reveal` | `backend.find_big_files` + [[risk.py]] `assess` | `scan:progress`, `scan:done` |
| Duplicados (`dups`) | `SpaceTabs.dups` | pages3.js | `dups_scan`, `dups_trash` | `backend.find_duplicates` | `dups:progress`, `dups:done` |
| Downloads antigos (`dl`) | `SpaceTabs.dl` | pages3.js | `dl_scan`, `trash` | `system.old_downloads` | `dl:done` |

- Itens de limpeza (caches de navegador, Steam, apps, temp…) são definidos em `backend.make_cleaners` (`_browser_caches`, `_app_caches`).
- Cancelamento: `Api._cancels[...]` (`dirs`, `dups`, `dl`, `files`).
- Apagar só o que o escaneamento achou (`Api._found`), sempre para a lixeira.
- Helpers JS de pages3.js: `driveOptions`, `riskPill`.
- Desde 2026-12-10: `steamapps\shadercache` saiu do item "Cache de apps" e virou o item `shaders` (desmarcado: apagar faz os jogos recompilarem e engasgarem). `MEMORY.DMP` e `Minidump` saíram de `wer` e viraram o item `bsod` (desmarcado, admin: é a pista de uma tela azul).
- Desde 2026-12-11: erro do Python no meio de Duplicados/Downloads antigos (só chega o evento `error`) para a espera e mostra `failBox` (web/wait.js); o resultado atrasado ainda entra. Lixeira em Duplicados/Downloads fica desligada enquanto o Python responde (`S.trashing`). Limpeza: "Analisar de novo" desligado durante a limpeza, o topo diz o item sendo limpo (`cl:step`), DISM e hibernação não rodam duas vezes (`S.dism`, `S.hib`).
- Teste sem Windows: mocks em `tools/uitest/mocks/sistema.js` (cenários em `window.SIS`: `n`, `empty`, `fail`, `long`, `t`).

**Arquivos grandes (2026-12-11)**: busca sem resultado diz "Nenhum arquivo maior que X em C:\" (`F.done`), filtro sem resultado diz "Nenhum arquivo com esse filtro". `trash` com erro ou resposta vazia vira aviso (antes TypeError). Erro do Python durante a busca (evento `error`) para a espera; só redesenha com a aba `files` aberta (`#list` existe em outras abas).
