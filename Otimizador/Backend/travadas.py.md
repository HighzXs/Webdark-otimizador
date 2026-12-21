---
tags: [backend]
---
# travadas.py — o que travou o PC

Roda enquanto o WebDark está aberto (inclusive na bandeja). Preferência `travadas_on` (ligada). Dois modos:

- **Jogo** (`_watch`): o do Modo game ou o programa da frente numa pasta de jogos.
- **Fora de jogo** (`_watch_desktop`, desde 2026-12-21): sem quadros. Anota quando o próprio monitor ficou 1 s ou mais sem rodar (PC inteiro parado) ou quando a janela da frente não respondeu a uma mensagem vazia em 1,2 s (`_stuck_app`). Só conta com mouse/teclado usados nos últimos 5 min; o tempo suspenso não conta (`_awake`). Programa de administrador com o WebDark sem admin não é testado. Imagem congelada só no vídeo (o resto rodando) não é vista.

| Parte | Onde |
|---|---|
| Quadros do jogo | `FrameReader` com `presentmon/PresentMon.exe` 2.6.1 (Intel, MIT; só admin). Engasgo: quadro ≥ 50 ms e ≥ 3x o normal; congelou: ≥ 1 s, janela "não respondendo" ou o próprio monitor parado |
| Leituras de 1 s | `_Counters` (PDH próprio, não usar `memwatch.counters()`), temperatura por `thermal.QuickTemp` |
| Programas | `snapshot` (NtQuerySystemInformation, ~6 ms; psutil custava 350 ms), `busiest` |
| Causa | `verdict` (regras, com os números), `judge` (junta o que houve fora de jogo); `windows_events` (System: driver de vídeo, disco interno, WHEA, falta de memória, Kernel-Power 41) |
| Travou de vez | caixa-preta `travadas_caixa.json` a cada 5 s; `_recover` na abertura só registra se o Windows confirmar o desligamento |
| Memória esvaziada | `refill`: muita página lida do disco com RAM sobrando (RAMMap, limpadores) |
| Calor | `_note_temp`/`heat()`: só conta se a média de 5 min passar de 90 °C (CPU) ou 85 °C (GPU); `calor.json` |
| Perguntar a uma IA | `relatorio.py` (`Api.travadas_report`): texto do momento + log do Windows em volta, sem nome do PC, IP e e-mail; só copia, não envia |
| Histórico | `travadas.json` (200 registros, 14 dias) |

O build leva `--add-data "presentmon;presentmon"` ([[Build e release]]). Tela: Saúde > Travadas ([[Saúde]]).
