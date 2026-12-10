---
tags: [frontend]
arquivo: web/index.html
---
# web/index.html

Esqueleto (janela sem a moldura do Windows desde 2026-12-05): `div.app#app` com
- `aside.dock#dock`: o menu em dock. Logo (`logo.png`, cópia pequena do `icon.png`) + nome, `#nav`, `#updside`, rodapé `.foot` com `#dockpin` (manter aberto), assinatura `.sig` e `#ver`. Textos que só aparecem com o dock aberto têm a classe `.lbl`.
- `.scrim#scrim`: escurece a tela quando o dock abre por cima.
- `.stage`: barra de topo `header.top` (`#crumb` é a área de arrastar a janela, classe `pywebview-drag-region`; `#pcname`, `#adminBtn`, `#helpfab` "Dicas"; `.winctl` com `#wmin`, `#wmax`, `#wclose`; `#busy`), depois `#updbar` e `#main`.
- `.grip` (8 bordas e cantos, `data-edge` e classe `g-n`…`g-sw`): redimensionar a janela. Não usar `.sw`/`.n` soltos: `.sw` é o interruptor (components.css) e já quebrou o canto de baixo à esquerda.

Depois de `.app`: `#toast` e `#modal`. CSS: `theme.css`, `components.css`, `tweaks.css` (telas de ajustes), `net.css` (Rede), `recs.css` (recomendações: `.rc-*` e o aviso `#rc-pop`), `mem.css` (Memória), `wait.css` (tela de espera das verificações, `.ww-*`).

Scripts em ordem (importa!): `core.js` → `wait.js` (tela de espera `workWait`, `revealList`, `refreshing`) → `pages.js` → `pages2.js` → `pages3.js` → `pages4.js` → `pages5.js` → `pagesnet.js` → `pagesmem.js` → `pagesgame.js` → `pagestweaks.js` → `pagesbios.js` → `pagesdisk.js` → `pages6.js` (grupos com abas) → `pageshelp.js` → `boot()`.

| Arquivo | Telas |
|---|---|
| pages.js | [[Início]], Arquivos grandes, [[Configurações]] |
| pages2.js | Bloatware, Programas, Inicialização, Processos |
| pages3.js | Limpeza, Pastas, Duplicados, Downloads antigos |
| pages4.js | Saúde, Energia e clock |
| pages5.js | Segurança, segundo plano, banner de atualização |
| pagesnet.js | Rede |
| pagesmem.js | Memória |
| pagesgame.js | FPS → Verificação |
| pagestweaks.js | telas de ajustes (FPS, Input Lag, Sistema, Memória, Rede, Armazenamento, Privacidade) |
| pagesrecs.js | [[Recomendações]]: opt-in em [[Configurações]], cartão no [[Início]] e aviso no canto (envolve `Pages.settings.mount` e `Pages.home.mount`; carrega depois de `pages.js` e `pages5.js`, antes de `pages6.js`) |
| pages6.js | grupos: FPS, Sistema, Memória, Rede ([[Otimização]]), [[Limpeza]], [[Apps]], [[Saúde]] |
| pageshelp.js | [[Ajuda]] |
