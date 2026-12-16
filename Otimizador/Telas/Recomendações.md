---
tags: [tela]
arquivos: [web/pagesrecs.js, web/recs.css]
---
# Recomendações (cartão no Início, aviso no canto e opt-in)

Não é um item de menu. Três pedaços em `web/pagesrecs.js`, todos em cima de [[usage.py]] (observa) e [[recs.py]] (decide):

1. **Opt-in e histórico** em [[Configurações]] (`#rc-box`). `rcConsent()` é o aviso de privacidade; o Início usa o mesmo.
2. **Cartão no Início** (`#rc-home`, entre as ações rápidas e as leituras ao vivo): envolve `Pages.home.mount` ([[Início]]). `rec_state` ao abrir e a cada 60 s com a tela aberta.
   - **Dock (beta)**: `rec_state().dock` (`{id: "dock:arcdock"}`) vira uma linha no topo do cartão (`dockHtml`) enquanto o dock não está instalado, não foi dispensado e este WebDark o trouxe. Não depende da observação. Conhecer abre [[Dock]]; Dispensar/Nunca sugerir usam `rec_act("dock:arcdock", ...)`.
   - Observação desligada: texto e botão "Ligar a observação" (`data-a="enable"`).
   - Ligada e aprendendo (`ready: false`): "faltam N dias" para as dicas de inicialização; as outras dicas já aparecem.
   - Cada dica (`.rc-row`): título, "~MB", texto, e botões conforme `actions`: **Fechar** (só se está aberto; o 1º clique vira "Fechar mesmo?" por 5 s, o 2º fecha, para não perder trabalho sem salvar), **Tirar da inicialização** (executa e mostra "Desfazer" por 25 s), **Ver alternativa(s)**, **Dispensar** (14 dias), **Nunca sugerir**.
   - Alternativas (`altHtml`): selo Oficial / Código aberto, de terceiros / De terceiros; para os dois últimos, o aviso "App de terceiros: não é feito por X"; "Abrir o site" (`rec_open_alt`, só https do catálogo) e o botão pequeno "Como funciona no seu PC" que abre `how` e a fonte (`evidence`). Sem alternativa, mostra a `tip` do catálogo.
   - Ao renderizar uma dica com `notify`, chama `rec_act(id, "seen")`: quem já viu o cartão não leva aviso no canto.
3. **Aviso no canto** (`#rc-pop`): `poll()` 90 s depois de abrir e a cada 15 min. Só mostra com a janela à vista, fora do Início e sem janela de confirmação aberta; o Python limita a 1 por dia (`pick_notify`). Some sozinho em 25 s. "Ver a dica" leva ao Início. `window.rcPollNow` existe só para teste.

Api: `rec_state`, `rec_act(id, close|startup_off|startup_on|dismiss|never|unnever|seen)`, `rec_open_alt`, `usage_*`. Ver [[webapi.py]].

- 1.4.6: dica `hot` (PC esquenta jogando) com botão **Ver a temperatura** (`data-a="thermal"` → `go("protect", "security")`). `altHtml` virou `window.rcAltHtml(r, howSet)` e também desenha as alternativas na Memória ([[Otimização]]).
