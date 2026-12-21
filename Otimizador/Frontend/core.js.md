---
tags: [frontend]
arquivo: web/core.js
---
# web/core.js — base da interface

| Parte | O quê |
|---|---|
| Helpers | `$`, `$$` (respeitam `muted`), `esc`, `fmt` (tamanho com vírgula decimal, pt-BR), `fmtNum`. Erro solto da Api (`unhandledrejection`) vira toast "Algo deu errado: …" no máximo a cada 10 s |
| Eventos | `handlers`, `window.__emit`, `on(evento, fn)`, **`OWNER`** (prefixo → id da tela/aba dona; pode ser lista, ex. `perf: ["power","storage"]`; sem dono = handler sempre roda), `current`, `curPage`, `INTAB` |
| Python | `ready`, `api` (Proxy → `window.pywebview.api`) |
| Avisos | `toast`, `adminPrompt`, `openModal`/`closeModal` (saída de 180 ms, ver [[Fluidez da interface]]), `modalBox` (base: uma caixa por vez; a de baixo responde "cancelar" se outra abrir por cima), `confirmBox`, `choiceBox`, `inputBox` (os três aceitam `bodyHtml`: corpo já escapado por quem chama), `busy` |
| Tema | `THEME_DEFAULT` (só `accent` e `font`), `applyTheme`, `accentIsLight`, `saveTheme` |
| Barra de topo | `setCrumb(aba)` monta seção / tela / aba; `go()` e `makeGroup` chamam. `boot()` preenche `#pcname` com `info.pc` |
| Dock | `dockSetup()`: abre ao passar o mouse (90 ms) ou com o teclado, fecha ao sair (160 ms) e ao escolher uma tela; `#dockpin` fixa aberto (`localStorage` `wd-dock-pinned`, classe `.pinned` no `#app`; a `.stage` desliza com `slideStage`, sem animar o grid). O que vem depois do `"-"` em `NAV` (Ajuda, Configurações) vai para `#navfix`, preso no pé do dock e nunca some (1.4.6). Em janela baixa o menu encolhe em dois degraus para caber inteiro (ver [[CSS]], "Menu em janela baixa") |
| Moldura | `frameSetup()`: `#wmin`/`#wmax`/`#wclose` chamam `api.win_min/win_max/win_close`; duplo clique no `#crumb` maximiza; maximizada põe `html.max` e tira o arrastar; as `.grip` acompanham o mouse e mandam `api.win_place(x, y, w, h)` (uma chamada por vez; mínimo vem de `api.win_rect()` `minw/minh`, 980x640 lógicos até chegar). `visibilitychange` visível chama `api.win_refresh()` |
| Ícones | `ICON(nome, classe)`: SVG de traço único (home, fps, input, system, mem, net, storage, bios, space, apps, privacy, heart, help, settings, folder, bolt, refresh, close, shield, wmin, wmax, wrestore, pin, unpin). **Não usar emoji como ícone** em menu, abas, títulos e botões novos |
| Animação | `boot()` inicia `.app-launch`. `go()` usa `.page-launch` (700 ms, conteúdo em 850 ms) na abertura e `.page-enter` (550 ms) na navegação. `makeGroup.open` monta a aba imediatamente, cancela a animação anterior e move o indicador em 420 ms (conteúdo da aba 480 ms). `motionEase` = `--ease-soft`. Ver [[Fluidez da interface]] |
| Leveza | `later(fn, ms)` agenda `fn` e, se a janela estiver escondida na hora (abriu com o Windows), espera aparecer; devolve a função que cancela (usada no Início e nas dicas). `SETTLE` (ms; `go()` põe 900 na abertura e 350 nas outras trocas): as telas esperam esse tempo antes de pedir leituras pesadas ao Python, uma por vez. `window.setInterval` é envolvido: com a janela escondida/minimizada (`document.hidden`) nenhum intervalo roda; durante um jogo (`gm:lean`, [[selflean.py]]) também não com a janela sem o foco (`gmLean`, `idle()`, `html.gm-quiet` pausa as animações). Bloco antes de `boot()`: 60 s sem mexer, ou janela escondida por 4 s, chama `api.shrink_self()` (RAM de reserva; ver [[webapi.py]]) |
| Rotas | `Pages`, **`NAV`** (menu: `[id, rótulo, ícone?]`; texto solto = título de seção, `"-"` = fio antes de Ajuda/Configurações; `NAV_ITEMS` = só os itens), `go(id, tab)`, `makeGroup(title, sub, tabs)` |
| Menu curto | `SIMPLE` (ids do menu curto), `fullMenu`, `drawNav()` (desenha só o que vale e o botão `#menumode`), `menuMode(full)` (grava com `api.ui_set`). `travadas` é item próprio só no menu curto; `go("protect", "travadas")` cai nele. Ir para uma tela escondida funciona: o menu continua curto |
| Início | `boot()`: monta menu, `api.info()` → `window.INFO` (admin, versão, drives, tema), botão de admin |

Ver [[Arquitetura]], [[Eventos]], [[Receitas]].
