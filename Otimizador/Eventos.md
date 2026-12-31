---
tags: [mapa, eventos]
---
# Eventos (Python → JS)

Emitidos em [[webapi.py]] por `self._emit(...)`. Escutados com `on("evento", fn)` no JS. O dono vem do `OWNER` em [[core.js]].

| Prefixo | Tela dona | Eventos | JS |
|---|---|---|---|
| `home:*` | home | `home:state` (fila e cartões) | pages.js ([[Início]]) |
| `clean:*` | (sem dono: o aviso sai em qualquer tela) | `clean:step`, `clean:done` | pages.js ([[Início]]) |
| `specs` | (sem dono) | `specs` | pages.js (Saúde > Ao vivo e ficha, `Pages.live`) |
| `summary` | home | `summary` (nenhuma tela usa mais) | — |
| `drv:*` | `drv` (aba Drivers) | `drv:done` (lista), `drv:deleted` | pagesdrivers.js |
| `lim:*` | `limits` (aba Limitações) | `lim:state` (linhas), `lim:test` (resultado do teste) | pagesbios.js ([[Hardware e BIOS]]) |
| `hw:*` | (sem dono; a tela confere se `#hwbox`/`#hwsteps` existem) | `hw:state` (dados de `hwcheck.read()`) | pagesbios.js ([[Hardware e BIOS]]) |
| `opt:*` | (sem dono; o Início confere se a tela existe) | `opt:progress` {i, n, name}, `opt:done` {applied, failed, reboot, admin, note} | pages.js ([[Início]], passo dos ajustes sem risco) |
| `scan:*` | files | `scan:progress` {n, dir} (n = -1: avaliando o risco), `scan:done` | pages.js (Arquivos grandes) |
| `cl:*` | clean | `cl:list`, `cl:size`, `cl:sized`, `cl:step`, `cl:log`, `cl:done`, `cl:dism_done` | pages3.js (Limpeza) |
| `dirs:*` | dirs | `dirs:list` | pages3.js |
| `dups:*` | dups | `dups:progress`, `dups:done` | pages3.js |
| `dl:*` | dl | `dl:progress` ({dirs, found, dir} ou {risk}), `dl:done` | pages3.js |
| `bloat:*` | bloat | `bloat:list`, `bloat:log`, `bloat:done` | pages2.js |
| `progs:*` | progs | `progs:list`, `progs:q`, `progs:qdone` | pages2.js |
| `idle:*` | idleapps | `idle:stage` ("list", "usage"), `idle:list` (Limpeza > Apps sem uso) | pages2.js |
| `start:*` | start | `start:stage` ("run", "task", "service"), `start:list`, `start:bulk`, `start:boot` (cartão Tempo para ligar) | pages2.js |
| `proc:*` | proc | (sem evento, resposta direta) | pages2.js |
| `health:*` | health | `health:stage` ("disks", "diag"), `health:ustage` ("updates", "drivers"), `health:disks`, `health:diag`, `health:upd`, `health:log`, `health:repair_done` | pages4.js |
| `game:*` | game | `game:stage` ("hw", "games"), `game:scan` | pagesgame.js (FPS > Verificação) |
| `sys:*` | (sem dono: desenha só se uma tela de ajustes está aberta) | `sys:state`, `sys:applied` | pagestweaks.js |
| `perf:*` | `["power", "storage"]` (dono pode ser lista) | `perf:clock` (pages4.js), `perf:log`, `perf:opt_done` (pagestweaks.js, Armazenamento) | pages4.js, pagestweaks.js |
| `sec:*` | security | `sec:cfg`, `sec:tick` | pages5.js |
| `mem:*` | mem | `mem:deep` (`pagefile`, `mmagent`, `admin`), `mem:freed` (resultado do Liberar memória), `mem:auto` | pagesmem.js ([[Otimização]]) |
| `net:*` | net | `net:dns`, `net:dns_progress`, `net:drivers`, `net:drvupd`, `net:log`, `net:repair_done` | pagesnet.js |
| `gm:*` | (sem dono) | `gm:state`, `gm:toast`, `gm:lean` {on} (core.js: intervalos e animações param sem o foco durante o jogo) | pagesgamemode.js ([[Modo game]]), core.js |
| (sem dono) | global | `error`, `confirm_close`, `update:available` (com `auto` e `ready`), `update:ready`, `update:progress`, `update:failed` | core.js / pages5.js |

Alguns nomes são montados em f-string (ex.: `…:log`, `…_done`): procure pelo prefixo em webapi.py.

Eventos `*:stage` alimentam a tela de espera `workWait` (`web/wait.js`, ver [[Fluidez da interface]]): marcam a etapa em que o Python está.
