---
tags: [frontend, estilo]
arquivos: [web/theme.css, web/components.css]
---
# CSS

- **web/theme.css**: variáveis em `:root` (`--accent` e `--on-accent` são trocadas por `applyTheme` em [[core.js]]; o resto é fixo) e o esqueleto: `.app` (grid: coluna do dock + conteúdo; `.pinned` alarga a coluna), dock `.dock` (placa `--dock` #17191d solta das bordas por `--gap`; fechado `--dock-w` 64px só com ícones, aberto `--dock-open` 236px por cima da tela com `.scrim`; `.lbl` some fechado; item ativo `--raised` + risquinho `--accent` na beira), `.logo`, `.navsec` (fechado vira um fio), `nav button`, `.foot`/`.pin`/`.sig`/`.ver`, `.stage`, barra de topo `.top` (`.crumb` arrasta a janela, `.topr`, `.pcname`, `.winctl` minimizar/maximizar/fechar em pílula, fechar vermelho no hover, `.busy`), bordas `.grip`, `.page`, `h1`, `h2`.
- **Movimento**: `.app-launch`, `.page-launch` e `.page-enter` cuidam da abertura e da entrada das telas (curva `--ease-soft`, mais lenta que `--ease`; `--ease` fica para cliques e botões). As abas animam o conteúdo em JavaScript e movem o indicador `.tab-marker` em CSS. Durações e detalhes em [[Fluidez da interface]].
- **web/components.css**: peças reutilizáveis: `.card`, `.panel`, `.tiles/.tile`, `.btn`, `.ghost`, `.sm`, `.chip`, `.tabs`, `.tabbody`, `.list`, `.row`, `.cb`, `.pill`, `.tag`, `.bar`, `.meter`, `.sw` (interruptor), `.set`, `.logbox`, `.modal/.dialog`, `.empty`, `.tools`, `.filters`, `.fld`. Seções no fim: atualização (`.updside`, `.updbar`), ajuda (`#helppanel`, `#tutor`), Início (`.specs`, `.spec`, `.drv`, `.live`), Verificação de jogos (`.gc-*`), telas de ajustes (`.tw-*`, `.rk`, `.tally`, `.segs`, `.adminbar`).

- **web/mem.css** (Memória, pagesmem.js): `.mb-bar`/`.mb-leg`/`.mb-stat`/`.mb-grid` (RAM por dentro), `.mt-row` (quem mais usa), `.mh-ev`/`.mh-sub` (apertos e vazamentos).
- **web/recs.css** (Recomendações, classes `rc-*`): `.rc-row` (título + `.rc-ram` em destaque, texto, botões à direita em `.rc-act`), `.rc-alts`/`.rc-alt` (alternativas com selo `.rc-b.oficial|aberto|terceiros`, `.rc-warn`, `.rc-how`), `.rc-undo`, `.rc-empty`, e o aviso `#rc-pop` (canto inferior direito, `z-index` 30, abaixo do `#modal`). Destaque só no número de MB.

- **web/wait.css** (tela de espera das verificações, `web/wait.js`): `.ww` (e `.ww.compact` dentro de seções da Saúde), `.ww-spin`, `.ww-bar.ind` (barra que anda; com porcentagem usa a `.wait-bar` da Limpeza), `.ww-now`, `.ww-slow`, `.ww-steps` (usa `.wait-list`), `.ww-ghost/.ww-g` (linhas-fantasma), `.ww-in` (resultado entrando em escada) e `.ww-refresh` (lista apagada + faixa no topo enquanto atualiza).

Antes de criar classe nova, procure uma parecida aqui.

## Regras do visual (preto chapado, 2026-12-04)
Feito com a skill design-taste-frontend (estilo `true-black-flat`, telas de app) e revisado com o Impeccable.

- **Camadas por claridade, sem borda e sem sombra.** `--bg` #0c0d0f (fundo e topo usam o mesmo; o dock usa `--dock`, um pouco mais claro), `--panel` #15171a (cartão), `--panel-2` #1e2125 (campo, aviso, ajuda), `--raised` #272a30 (trilho de barra, botão pequeno). Fios: `--line` (separa lateral e topo), `--line-2` (separa linhas dentro do cartão), `--control` #44474e (contorno de botão secundário, interruptor desligado). Texto: `--text`, `--soft`, `--muted`, `--faint`.
- **Sem vidro, sem desfoque, sem brilho, sem degradê.** O tema antigo tinha blur e brilho; `applyTheme` ignora esses campos.
- **Botões em pílula.** Principal `.btn` = branco com texto preto; perigo `.btn.red`; secundário `.ghost` = contorno cinza. `.sm` deixa com 30px. Altura padrão 36px.
- **A cor de destaque tinge a interface** (1.4.6): `--bg`, `--panel`, `--panel-2`, `--raised`, `--inset`, `--dock`, `--line`, `--line-2`, `--control` são `color-mix(in oklab, var(--accent) N%, cor base)` em theme.css; `--accent-soft` (16%) e `--accent-line` (45%). Cheia no botão principal `.btn` (texto `--on-accent`), item ativo do menu (fundo `--accent-soft`, ícone `--accent`), aba ativa, foco, seleção, interruptor, barras. Padrão verde-limão #c6f24e; o usuário troca em Configurações.
- **Status** (fixo, não segue o destaque): ok #c6f24e em #222a10, atenção #e5a93b em #2b2414, perigo #ef6b78 em #2c1a20. Mesmos pares em `.pill`, `.tag`, `.rk`, `.adminbar`, `.adminnote`.
- **Menu**: item ativo só fica branco (texto e ícone), sem fundo. Seções com rótulo pequeno em sentence case.
- **Barra de topo** (`header.top`, 56px, mesmo fundo): caminho seção / tela / aba à esquerda (`setCrumb` em [[core.js]]); à direita nome do PC (ponto verde = administrador), "Reabrir como administrador" (`#adminBtn`) e "Dicas" (`#helpfab`). A barra de atividade `#busy` é o fio de 2px embaixo dela.
- **Abas** (`.tabs .chip`): texto, ativa em branco com linha branca de 2px.
- **Grupos de ajuste em duas colunas** (`.tw-grp`): rótulo à esquerda (`.tw-lab`: nome, "X de Y ligados", resumo de risco) e cartão com as linhas à direita. Abaixo de 1080px vira uma coluna. A tela Configurações usa o mesmo padrão.
- **Linha de ajuste** `.tw-row`: nome + etiquetas `.rk.med` / `.rk.high` / `.rk.boot`, explicação, link "O que muda e o que pode dar errado" que abre `.warn` (blocos com título curto em negrito). A janela de confirmação usa o mesmo texto formatado (`confirmBox({ bodyHtml })`).
- Rótulos em sentence case (nada de caixa-alta; nada de "kicker" acima de título). Números em `tabular-nums` (já no `body`). Pesos até 600.
- Sem emoji nem símbolo-ícone na interface: ícones só por `ICON()`. A marca de "feito" é desenhada em CSS (`.cb.on::after`, `.step .num .tick`). Exceção: a assinatura do rodapé (marcada `taste-skill-ignore`).
- Fonte: Segoe UI Variable (nativa do Windows; o app é offline e não carrega fonte de fora).
