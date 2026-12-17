---
tags: [backend]
arquivo: usage.py
---
# usage.py — observa o uso do PC

Só roda se o usuário ligar em [[Configurações]] (pref `usage_on` = True; `None` = nunca perguntado). Uma thread (`Observer`, criada na [[webapi.py]]) lê a cada 30 s e soma por programa e por dia: tempo aberto (`run`), tempo em foco (`fg`), RAM e CPU médias (somas × segundos), maior número de processos (`pmax`) e os mesmos números só enquanto joga (`g`, `gram`, `gcpu`, `gfg`).

- **Privacidade**: só o nome do `.exe` e números, nunca título de janela. Arquivo `%APPDATA%\FaxinaVarzea\usage.json` (versão 1, 30 dias, gravação a cada 5 min e ao sair). `Observer.clear()` apaga tudo.
- `read_now(game_fn, cpu=True)`: retrato do que roda agora (`apps` por exe com `ram_mb`, `cpu`, `n`, `since`; `fg`; `idle`; `gaming`; `game_exe`). Fica de fora: processos do Windows e `PROTECTED`/`PROTECTED_PARTS` (antivírus, drivers, anti-cheat, WebDark), processo sem caminho legível (serviço), e o jogo com o que vem na pasta dele (`mem.GAME_PATHS`). `cpu=False` pula a CPU para não atrapalhar a medida da thread.
- Foco: janela da frente (`GetForegroundWindow`). Sem teclado/mouse por 5 min (`GetLastInputInfo`) o foco não conta. Tela bloqueada = sem foco. Sono do PC (leitura > 90 s depois) conta só 30 s.
- "Jogando": `GameMode.current_game()` (só com o Modo game ligado) ou a janela da frente estar numa pasta de jogo.
- `closable_now(game_fn, never, wait=1.0)`: programas escondidos pesando agora (sem janela visível, nem filho de programa com janela; fora serviço, Windows, protegido, jogo, "Nunca sugerir" e `KEEP_OPEN`: voz, música, som, periféricos, VPN, gravação). CPU e GPU 3D (PDH) medidas em `wait` s. A escolha sem ler o PC é `pick_closable`.
- `stats(data, now, window_days=7)`: junta a janela por programa (médias, `last_focus`, `temp_avg`) e devolve `active_days`, `observed_days` e `temp` (média e pico de CPU/GPU, geral e só jogando). `is_protected(exe)`.
- Temperatura (1.4.6): `Observer(game_fn, temp_fn)`; cada leitura soma em `data["temps"][dia]` (chaves `c`/`g`/`gc`/`gg` + `s` soma °C·s, `t` tempo, `m` pico) e por programa `tc`/`tt`. Sem mudar `VERSION` (o histórico antigo continua).

Consome: [[recs.py]]. Pontos de teste: `Observer.apply(snap, dt, now)` aceita uma leitura montada à mão.
