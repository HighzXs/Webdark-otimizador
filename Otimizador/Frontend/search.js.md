---
tags: [frontend]
arquivos: [web/search.js, web/search.css]
---
# Pesquisa (botão "Pesquisar" no topo, Ctrl+K)

Digita o que quer fazer ("limitar rede") e vai para a tela, a parte da tela ou o ajuste.

- `LUGARES`: lista escrita à mão `[título, tela, aba, onde rolar, outras palavras]`. "Onde rolar" é `#id` de um cartão ou o começo do texto de um título. **Tela, aba ou cartão novo: acrescentar aqui.**
- Ajustes: `api.search_index()` (ver [[webapi.py]]), uma vez por abertura do app.
- `find(q)`: sem acento, ignora palavras como "quero" e "o", toda palavra tem que bater no título, no nome da tela/aba ou nas outras palavras. Até 8 resultados.
- Abrir: `go(tela, aba)`; ajuste usa `TW.want(key)` (web/pagestweaks.js abre o subtema e marca a linha); o resto usa `reveal()` (espera aparecer, rola e pisca `.sb-hit`).
