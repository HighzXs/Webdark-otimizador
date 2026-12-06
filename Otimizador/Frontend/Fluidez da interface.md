---
tags: [frontend]
---
# Fluidez da interface

O objetivo é dar resposta imediata ao clique e suavizar a entrada e a desaceleração. As novas transições terminam em até 500 ms e os controles ficam disponíveis durante o movimento. Leituras do Windows podem levar mais tempo.

| Área | Implementação |
|---|---|
| Abertura e páginas | `boot()` aplica `.app-launch`. `go()` monta a página imediatamente com `.page-launch` (420 ms) ou `.page-enter` (340 ms). Os efeitos ficam em `web/theme.css`. |
| Abas | `makeGroup` em `web/core.js` anima o conteúdo por 320 ms conforme a direção da troca. Cancela o movimento anterior ao trocar ou sair. O indicador `.tab-marker` acompanha a aba selecionada e recalcula a posição ao mudar o tamanho dos botões. |
| Nota do PC | `Pages.home` em `web/pages.js` usa `TW.state.user` e `TW.state.sys` para marcar as duas leituras. Enquanto espera, exibe uma varredura sobre a grade do radar. Quando os dois resultados chegam, a nota fica disponível e o radar de espera desaparece em 380 ms. |
| Gráficos ao vivo | No Início, os gráficos reutilizam as polilinhas SVG e interpolam por 280 ms. Em Rede, `slideChart` em `web/pagesnet.js` desloca o histórico no canvas por 300 ms, preserva as lacunas e encerra o movimento ao inspecionar um ponto. Ambos param a animação ao sair da tela. |
| Controles e progresso | `web/components.css` suaviza interruptores e barras. `web/tweaks.css` anima a expansão dos avisos em 320 ms. Início recebe `opt:progress` e `clean:step`; Limpeza e Pastas usam `scanWait` em `web/pages3.js` com eventos reais do Python. |
| Movimento reduzido | `prefers-reduced-motion` reduz as transições CSS. `reducedMotion` e `animateReading` em `web/core.js` aplicam o valor final direto nas animações dos gráficos. |
| Ficha técnica | `system.format_specs()` tolera respostas nulas e ignora itens inválidos no inventário de GPU, memória e discos. |

## Verificação

Os testes em JavaScript simularam troca rápida de abas, atualização dos gráficos, movimento reduzido e progresso. O app abriu no WebView2 carregando o HTML local. A ficha técnica retornou sem erro após a correção. A consulta real de ajustes do Windows ainda estava pendente após 29 segundos no ambiente de teste.

Ver [[core.js]], [[CSS]], [[Início]] e [[Otimização]].
