---
tags: [frontend]
---
# Fluidez da interface

O objetivo é dar resposta imediata ao clique e suavizar a entrada e a desaceleração. Os controles ficam disponíveis durante o movimento. Leituras do Windows podem levar mais tempo.

**2026-12-06, mais lento e mais macio, e abertura em escada.** As entradas ficaram mais lentas por pedido do usuário (curva `--ease-soft` em `web/theme.css`: sai devagar e assenta aos poucos) e a abertura não puxa mais tudo de uma vez.

| Área | Implementação |
|---|---|
| Abertura e páginas | `boot()` aplica `.app-launch` (dock 700 ms, barra de topo 600 ms com 80 ms de atraso). `go()` monta a página imediatamente com `.page-launch` (700 ms; o 2º bloco da página, o conteúdo, entra em 850 ms com 140 ms de atraso) ou `.page-enter` (550 ms). Os efeitos ficam em `web/theme.css`. Dock ao abrir/fechar 340 ms, aviso (`#toast`) 400 ms, janela de confirmação 340 ms, avisos de ajuste (`.tw2-detail`) 450 ms. |
| Abertura em escada | `go()` define `SETTLE` (900 ms na abertura, 350 nas trocas). No Início só o barato (CPU/memória) sai na hora; depois de `SETTLE`: ajustes do usuário e varredura de sistema; `+700`: ping; `+1300`: resumo da faxina; `+1800`: dicas; `+2200`: ficha técnica. No Python as leituras de PowerShell vão uma por vez (`Api._heavy`), com prioridade baixa e a última leitura vem do disco na hora (`cache.py`). Ver [[webapi.py]]. |
| Janela escondida | `window.setInterval` (em `core.js`) não roda com `document.hidden`; `pullLive`/`pullPing` e `refresh` das dicas também conferem. A barra `.busy` só anima com `.on`. |
| Fixar o menu (dez/2026) | `dockSetup` em `core.js`: a coluna do grid muda de uma vez (um layout só) e a `.stage` desliza até o lugar novo com `translate` em 340 ms (`slideStage`, técnica FLIP). Antes o `.app` animava `grid-template-columns` e refazia a página inteira a cada quadro (10 de 47 quadros perdidos com a CPU 4x mais lenta; agora 1). O `.dock` tem `contain: layout paint style`, então abrir/fechar refaz só o dock. |
| Janelas e avisos (dez/2026) | `openModal`/`closeModal` em `core.js`: a janela de confirmação sai em 180 ms (`.modal.out`, sem clique durante a saída); abrir outra no meio cancela o fechamento. `inputBox` fecha com Esc como as outras. O aviso do canto das dicas (`#rc-pop`, pagesrecs.js) lê o estilo fechado antes de ganhar `.on`, senão aparecia sem deslizar. Esqueletos `.tw-skel` piscam por opacidade (antes cor de fundo, que repintava a cada quadro). |
| Abas | `makeGroup` em `web/core.js` anima o conteúdo por 480 ms conforme a direção da troca (16 px). Cancela o movimento anterior ao trocar ou sair. O indicador `.tab-marker` (420 ms) acompanha a aba selecionada e recalcula a posição ao mudar o tamanho dos botões. |
| Nota do PC | `Pages.home` em `web/pages.js` usa `TW.state.user` e `TW.state.sys` para marcar as duas leituras. Enquanto espera, exibe uma varredura sobre a grade do radar. Quando os dois resultados chegam, a nota fica disponível e o radar de espera desaparece em 380 ms. |
| Gráficos ao vivo | No Início, os gráficos reutilizam as polilinhas SVG e interpolam por 280 ms. Em Rede, `slideChart` em `web/pagesnet.js` desloca o histórico no canvas por 300 ms, preserva as lacunas e encerra o movimento ao inspecionar um ponto. Ambos param a animação ao sair da tela. |
| Controles e progresso | `web/components.css` suaviza interruptores e barras. `web/tweaks.css` anima a expansão dos avisos em 320 ms. Início recebe `opt:progress` e `clean:step`; Limpeza e Pastas usam `scanWait` em `web/pages3.js` com eventos reais do Python; os números andam 22% do que falta a cada 1/60 s medido pelo relógio (mesma velocidade em 60 ou 144 Hz). |
| Telas de verificação (2026-12-10) | `workWait` em `web/wait.js` (CSS em `web/wait.css`) dá a todas as leituras sem porcentagem o mesmo jeito da Limpeza: giro, barra que anda (ou porcentagem real), relógio, "Agora:", lista de etapas marcadas pelo Python (`*:stage`, ver [[Eventos]]), linhas-fantasma e, depois de 8 s, uma frase explicando a demora. Usada em Apps (Programas, Sem uso, Bloatware, Inicialização), Processos, Arquivos grandes, Duplicados (porcentagem real ao comparar), Downloads antigos, FPS > Verificação, Saúde (versão `compact` em cada seção) e BIOS. `W.put(box)` só desenha se a espera ainda não está na tela, então os avisos rápidos não reiniciam as animações. O resultado entra com `revealList` (linhas sobem em escada). "Atualizar" com lista na tela usa `refreshing(card, true)`: a lista fica apagada e uma faixa anda no topo, sem voltar para a tela vazia. Erro do Python no meio (só o evento `error`): `failBox(oque, msg)` em `web/wait.js` troca a espera por uma mensagem com "Tentar de novo" (`data-a="retry"`). |
| Movimento reduzido | `prefers-reduced-motion` reduz as transições CSS. `reducedMotion` e `animateReading` em `web/core.js` aplicam o valor final direto nas animações dos gráficos. |
| Ficha técnica | `system.format_specs()` tolera respostas nulas e ignora itens inválidos no inventário de GPU, memória e discos. |

## Verificação

Os testes em JavaScript simularam troca rápida de abas, atualização dos gráficos, movimento reduzido e progresso. O app abriu no WebView2 carregando o HTML local. A ficha técnica retornou sem erro após a correção. A consulta real de ajustes do Windows ainda estava pendente após 29 segundos no ambiente de teste.

Ver [[core.js]], [[CSS]], [[Início]] e [[Otimização]].

## Medição (dez/2026)
Playwright com uma Api falsa e a CPU 4x mais lenta (`Emulation.setCPUThrottlingRate`), contando quadros acima de 25 ms e eventos Layout/Paint do trace. Fixar o menu: 10 → 1 quadro perdido; soltar: 8 → 0. Abrir detalhes de um ajuste, trocar de aba e abrir/fechar o dock já ficavam em 60 fps.
