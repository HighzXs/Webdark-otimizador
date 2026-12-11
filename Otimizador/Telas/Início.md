---
tags: [tela]
id: home
js: web/pages.js
---
# Início (`Pages.home`)

**JS**: `web/pages.js` → `Pages.home`. Banner de atualização: `updBanner` em `web/pages5.js`.

## O que tem na tela
- **Nota de otimização (0-100)**: por área (FPS, Input Lag, Sistema, Memória, Rede, Armazenamento, Privacidade) = quanto dos ajustes daquela tela já está ligado. Peso: sem risco 1, risco médio 0,5, risco alto 0 (a nota nunca empurra para risco alto). Nota geral = média das áreas. Usa o estado de `TW` ([[Otimização]]); o Início assina com `TW.watch(paintScore)` e chama `TW.load()` ao abrir.
- **Radar** (`radar()`, SVG): um eixo por área; a área mais fraca fica em âmbar no radar e na lista. Clicar numa área leva para a tela de ajustes dela (`data-go`).
- **Otimizar tudo** (`optimize()`): liga só os ajustes **sem risco**, que existem no PC e estão desligados (`pending()`, mesma regra do Python: sem risco e `auto !== false`). Sem administrador, oferece reabrir como admin ou ligar só os do usuário. Mostra quantos por área antes de começar. Progresso e resultado ficam no cartão; o que falhou abre numa janela.
- **Ações rápidas**: Faxina rápida (`#go`, roda aqui mesmo), O que abre com o Windows (→ Apps / Inicialização), DNS mais rápido (→ Rede / Conexão), Verificar os jogos (→ FPS / Verificação).
- **Ao vivo** (`.live4`): processador, memória, disco do sistema (uso do C: e MB/s agora) e ping, com mini gráfico dos últimos 30 pontos. `live` a cada 2 s, `ping` a cada 4 s.
- **Recomendações** (`#rc-home`, entre as ações rápidas e o ao vivo): vem de `web/pagesrecs.js`, que envolve `Pages.home.mount`. Ver [[Recomendações]].
- **Ficha técnica** (`#specs`).

| O quê | Api ([[webapi.py]]) | Python | Eventos |
|---|---|---|---|
| Faxina e contagem de inicialização | `summary` | `backend.quick_summary` | `summary` |
| CPU, memória, discos, bytes lidos/gravados | `live` | psutil | — |
| Ping | `ping` | conexão TCP com 1.1.1.1:443 | — |
| Otimizar tudo | `optimize_all` | [[tweaks.py]], [[system.py]], [[regtweaks.py]] | `opt:progress`, `opt:done` |
| Ficha do PC | `specs` | `system.format_specs` | `specs` |
| Faxina rápida | `quick_clean` | `backend.make_cleaners` / `run_cleaner` | `clean:step`, `clean:done`, `clean:freed` |

Ponto de restauração e Procurar atualização ficam em [[Configurações]].

Ver [[Eventos]], [[Arquitetura]].

Para a varredura, a transição para a nota e a atualização dos gráficos ao vivo, ver [[Fluidez da interface]].

**Abertura em escada** (2026-12-06): `mount` só pede `live` na hora; `show` e `mount` agendam o resto com `later(fn, SETTLE + n)` (espera a janela aparecer, ver [[core.js]]) e guardam as funções de cancelar em `st.later` (o `unmount` cancela): `TW.load()` em `SETTLE`, ping em `+700`, resumo da faxina em `+1300`, ficha técnica em `+2200`. A nota usa a cópia em disco da última varredura até a leitura de verdade chegar (`sys:state` com `cached: true`). `TW.load(true)` (depois de "Otimizar tudo") força leitura nova. `pullLive`/`pullPing` não fazem nada com a janela escondida.

**Falhas (2026-12-11)**: erro do Python no meio de "Otimizar tudo" ou da faxina rápida (evento global `error`) solta o botão (`st.opt`/`st.cleaning`), senão ficava "Otimizando…" para sempre; `optimize_all` que dá erro ao começar vira aviso. Sem nenhuma área medível a nota mostra "–" (antes "0" com "Todos os ajustes… ligados"). O resumo que terminou sem `junk`/`startup` não fica em "Medindo…". `live` com erro é ignorado. Teste sem Windows: `tools/uitest/mocks/otimizacao.js` (cenários em `window.SCEN`).
