---
tags: [tela, grupo]
id: apps
js: web/pages2.js
---
# Apps (`Pages.apps`)

Grupo em `web/pages6.js` (abas: Programas instalados, Sem uso, Bloatware, Inicialização). Código em `web/pages2.js`:

| Aba (id) | Objeto | Api ([[webapi.py]]) | Python ([[backend.py]]) | Eventos |
|---|---|---|---|---|
| Bloatware (`bloat`) | `Pages.bloat` | `bloat_scan`, `bloat_remove` | `list_appx`, `remove_appx`, regras `BLOAT_RULES`, `PROTECTED`, `HIDE_PREFIX` | `bloat:list`, `bloat:log`, `bloat:done` |
| Programas instalados (`progs`) | `Pages.progs` | `progs_scan`, `prog_uninstall`, `progs_uninstall_many`, `progs_queue_skip`, `progs_queue_stop` | `list_programs`, `launch_uninstaller`, `uninstall_and_wait`, `SUSPECT` | `progs:list`, `progs:q`, `progs:qdone` |

| Sem uso (`idleapps`, 1.4.6) | `Pages.idleapps` | `progs_idle_scan`, `prog_uninstall` | `lastuse.py`: `scan`, `userassist` (HKCU UserAssist, ROT13), `prefetch` (C:\Windows\Prefetch, só admin), `folder_of`, `is_dependency`, `IDLE_DAYS` = 60 | `idle:list` |

- **Sem uso**: junta UserAssist, Prefetch, `last_focus` do histórico de uso e o que está aberto; entra quem não abre há 60+ dias ou nunca foi visto (se instalado há 60+ dias ou sem data). Runtimes, drivers e antivírus ficam de fora (`_DEPENDENCY`).
- **Desinstalar em lote**: fila na Api (`_uq_busy`, `_uq_skip`, `_uq_cancel`). `uninstall_and_wait` espera o desinstalador e os processos filhos (`_descendants`) e confere se a chave do registro sumiu (`regkey_exists`).
- Categorias do bloatware na tela: `LEVEL_TITLE` (lixo / opcional / outro).

## Inicialização (`start`) — `Pages.start` em pages2.js (aba de Apps desde 2026-12-04)
Api: `start_scan`, `start_set`, `start_disable_recommended`. Python: [[startup.py]] (`list_startup`, `set_enabled`, `ADVICE`). Eventos: `start:list`, `start:bulk`.

## Erros (2026-12-11)
As quatro abas escutam `error` (sem dono no `OWNER`): se estavam lendo, param a espera e mostram `failBox` com "Tentar de novo" (`data-a="retry"` chama `load`). Só desenham com a própria aba aberta (`current`), porque `#list` é repetido. O `busy(-1)` do resultado só sai se ainda estava lendo. Inicialização: contador vazio e "Desligar os recomendados" desligado até a 1ª lista.
