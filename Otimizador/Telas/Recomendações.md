---
tags: [tela]
arquivos: [web/pagesrecs.js, web/recs.css, web/pages.js]
---
# Recomendações (aviso no canto e opt-in)

Não é um item de menu. Observa em [[usage.py]], decide em [[recs.py]]. O cartão no Início saiu em 2026-12-21: agora as dicas entram na **fila** ([[Início]]): pesados nos passos `close`, sem uso no passo `startup`.

Em `web/pagesrecs.js`:

1. **Opt-in e histórico** em [[Configurações]] (`#rc-box`). `rcConsent()` é o aviso de privacidade.
2. **Alternativas leves**: `window.rcAltHtml(r, howSet)`, usado na Memória ([[Otimização]]). Selo Oficial / Código aberto, de terceiros / De terceiros, aviso para os dois últimos, "Abrir o site" (`rec_open_alt`, só https do catálogo) e "Como funciona no seu PC".
3. **Aviso no canto** (`#rc-pop`): `poll()` 90 s depois de abrir e a cada 15 min. Só mostra com a janela à vista, fora do Início e sem janela de confirmação aberta; o Python limita a 1 por dia (`pick_notify`). Some sozinho em 25 s. "Ver a dica" leva ao Início. `window.rcPollNow` existe só para teste.

Api: `rec_state`, `rec_act(id, close|startup_off|startup_on|dismiss|never|unnever|seen)`, `rec_open_alt`, `usage_*`. Ver [[webapi.py]].

- 1.4.6: dica `hot` (PC esquenta jogando) com botão **Ver a temperatura** (`data-a="thermal"` → `go("protect", "security")`). `altHtml` virou `window.rcAltHtml(r, howSet)` e também desenha as alternativas na Memória ([[Otimização]]).
