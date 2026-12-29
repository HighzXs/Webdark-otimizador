---
tags: [tela]
id: home
js: web/pages.js
---
# Início (`Pages.home`)

**JS**: `web/pages.js` → `Pages.home`. **CSS**: `web/home.css` (`.hm-*`). **Python**: `fila.py` (ordem e textos) e `Api.home_*` em [[webapi.py]]. Banner de atualização: `updBanner` em `web/pages5.js`.

## O que tem na tela (desde 2026-12-21, ver [[Plano Início e algoritmo]])
- **4 cartões** no topo (`cardsHtml`): temperatura (com "CPU sem limite" ou "CPU limitada agora"), disco do Windows, travadas da semana, tempo para ligar. Cada um abre a tela dele (`data-to`).
- **Fila do que fazer** (`queueHtml`): no máximo 5 passos; o resto vira "E mais N coisas". Sem passos: "Tudo certo". Cada passo tem um botão e "Agora não" (adia 7 dias, `home_snooze`).
- **"Saber mais"** em cada passo (`more`, textos em `MORE`).
- A limpeza do Início nunca inclui `browsers` nem `appcache`; o que a última limpeza não conseguiu apagar (`prefs.junk_left`) não volta a ser oferecido. Ajuste já tentado (`prefs.opt_tried`, `home_state().tried`) fica 30 dias sem ser oferecido.
- **Dica do dock** (`dockHtml`), abaixo da fila: `home_state().dock`. Ver [[Dock]].
- O menu é agrupado (ver [[core.js]]); não há mais aviso de menu curto.

A nota 0-100 e o radar saíram. Gráficos ao vivo e ficha técnica foram para Saúde ([[Saúde]], aba "Ao vivo e ficha").

## Os passos
| id | De onde vem | Botão faz |
|---|---|---|
| `disk:*`, `full` | `health.disk_health`, espaço livre no C: | abre a tela |
| `stutter`, `hot`, `reboot`, `boot` | [[travadas.py]], `travadas.Detector.heat()` (média de 5 min), `health`, [[boottime.py]] | abre a tela |
| `limit` | `limite.py`: contador "% Performance Limit" agora e evento 37 (Kernel-Processor-Power) dos últimos 7 dias, só os de 60 s ou mais | abre Temperatura |
| `close` | `usage.closable_now` (marcados) + dicas de `rec_state` (desmarcados) | lista → `home_close` |
| `clean` | `Api._quick_cleaners` + `backend.measure` | lista → `quick_clean(keys)` |
| `tweaks` | montado no JS com o estado de `TW` ([[Otimização]]): sem risco, existe, desligado | `optimize()` → `optimize_all` |
| `startup` | `startup.list_startup_fast` (conselho "off" ou sem uso) | lista → `home_startup` |

Todo passo que muda algo mostra a lista e só age depois do "sim". `home_close` e `home_startup` só aceitam o que a fila mostrou.

Os limites (quando um passo aparece) e a ordem estão no começo de `fila.py`.

| O quê | Api ([[webapi.py]]) | Eventos |
|---|---|---|
| Fila e cartões | `home_state(scan, again)` | `home:state` |
| Adiar um passo | `home_snooze` | — |
| Fechar / tirar da inicialização | `home_close`, `home_startup` | — |
| Limpeza | `quick_clean` | `clean:step`, `clean:done` (rodam mesmo fora do Início) |
| Ajustes sem risco | `optimize_all` | `opt:progress`, `opt:done` |

## Abrir sem pesar
`home_state` responde na hora com o que já foi lido; o que venceu (`Api._HOME_TTL`) é lido numa thread e chega em `home:state`. Limpeza, discos e boot ficam guardados em disco (`cache.py`, `home_<chave>`) e passam pelo `Api._heavy`. No `mount`: `home_state(false)` já, `load()` em `SETTLE + 600`, depois a cada 30 s; `show` chama `TW.load()` em `SETTLE`.

Ver [[Eventos]], [[Arquitetura]].
