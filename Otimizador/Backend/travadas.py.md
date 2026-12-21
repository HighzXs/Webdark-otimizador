---
tags: [backend]
---
# travadas.py — o que travou o jogo

Roda só enquanto há jogo (o do Modo game ou o programa da frente numa pasta de jogos). Preferência `travadas_on` (ligada).

| Parte | Onde |
|---|---|
| Quadros do jogo | `FrameReader` com `presentmon/PresentMon.exe` 2.6.1 (Intel, MIT; só admin). Engasgo: quadro ≥ 50 ms e ≥ 3x o normal; congelou: ≥ 1 s, janela "não respondendo" ou o próprio monitor parado |
| Leituras de 1 s | `_Counters` (PDH próprio, não usar `memwatch.counters()`), temperatura por `thermal.QuickTemp` |
| Programas | `snapshot` (NtQuerySystemInformation, ~6 ms; psutil custava 350 ms), `busiest` |
| Causa | `verdict` (regras, com os números); `windows_events` (System: driver de vídeo, disco interno, WHEA, falta de memória, Kernel-Power 41) |
| Travou de vez | caixa-preta `travadas_caixa.json` a cada 5 s; `_recover` na abertura só registra se o Windows confirmar o desligamento |
| Histórico | `travadas.json` (200 registros, 14 dias) |

O build leva `--add-data "presentmon;presentmon"` ([[Build e release]]). Tela: Saúde > Travadas ([[Saúde]]).
