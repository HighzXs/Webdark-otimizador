---
tags: [backend]
arquivo: gamemode.py
---
# gamemode.py: Modo game

Com um jogo aberto, deixa mais leves os apps de [[mem.py]] `GROUPS` que estão fora da tela, sem parar a chamada nem a música. Substitui o antigo `AutoFreeze` da Memória (a preferência `mem_auto` vira `gamemode` uma vez). O congelar na mão continua no `Freezer` de [[mem.py]].

- `GameMode(freezer, prefs, save, emit)`: criado na [[webapi.py]]. Duas threads: leitura a cada 4 s e, só enquanto há algo mexido, a janela da frente a cada 0,3 s (abriu um app mexido: ele volta na hora e fica 90 s em paz).
- Jogo: `_candidate()` (GameConfigStore, pastas de jogo, tela cheia exclusiva; ou dois sinais médios: janela sem borda cobrindo o monitor, "tela cheia" do Windows, GPU 3D >= 20%). Confirma em 2 leituras; acaba quando o processo fecha, fica minimizado 3 leituras ou fica 60 s fora de foco com a GPU parada (o contador de GPU do jogo só é lido depois de 30 s fora de foco).
- Leitura `_scan()`: processos por app com papel (`role_of`), som por processo (`_Audio`, Core Audio via comtypes), voz do Discord (`discord_voice` carregado), janelas visíveis (`_windows`, `coverage` em grade de 24 px; se a janela mais alta cobre o monitor inteiro, ela leva 1.0 sem percorrer a grade).
- `plan(gid, procs, call, playing, rule)`: função pura (testada). Nunca pausa principal, GPU, serviços, crashpad nem processo com som; processo com som nem é aliviado. Steam nunca. Navegador nunca pausa em "auto" (pausado, a transmissão no Meet/Discord fica preta): só alivia, e com o microfone em uso nem isso. "Congelar" continua pausando.
- Ações (`_act`): grava antes em `%APPDATA%\FaxinaVarzea\gamemode.json` (versão, PID, hora de criação, pausado, prioridade antiga); aliviar = prioridade de memória 2 + esvaziar o working set; pausar = suspender + esvaziar. Um processo a cada 0,25 s, 8 s depois do jogo confirmado.
- Desfazer: fim do jogo, desligar, mudar regra, fechar o WebDark (`shutdown` no `_shutdown`) e na próxima abertura se foi morto (`_recover`). Retoma só o que ele pausou.
- Spotify parou de tocar com a interface pausada: a interface volta e não pausa mais nesse jogo.

## Perfis (2026-12-12)
`OPTS` é o que um perfil pode ligar; `PRESETS` = leve (`power`, `lean`), normal, agressivo (tudo); `custom` fica em `gamemode.custom`. Preferências: `profile` (geral), `games[exe] = {name, profile}` (perfil só daquele jogo; "" = geral), `reopen` (ask/always/never). `_profile()`, `_game_profile()`, `_opts()` = itens do perfil que vale agora; o snapshot `opts` mostra o perfil geral. Quem tinha mexido nos interruptores antigos vira Personalizado.
- Serviços, updaters e apps: [[gamequiet.py]], em `_quiet_tick` (uma vez por jogo aberto, `_qkey`), voltam no `_extras_off`; registro em `gamemode.json` chave `quiet`.
- `_end(why, wait)`: minimizado ou parado → tudo volta, mas os apps fechados só são oferecidos quando o processo do jogo some (`_owe`). `_offer()` segue `reopen`; `ask` chama o callback `ask` (a [[webapi.py]] mostra a janela e emite `gm:reopen`).
- Api: `gm_profile`, `gm_game_profile`, `gm_reopen`, `gm_reopen_pref`, `gm_reopen_pending`.

## Extras durante o jogo (2026-12-10)
Preferências `gamemode.power` e `gamemode.lean` (ligadas por padrão; `OPTS`, `_opts()`, Api `gm_opt` → `set_opt`). Ligam em `_extras()` na mesma hora do `_reconcile` (passado o `DELAY`); desligam em `_extras_off()` no `_end` e no `shutdown`.
- Energia de jogo: [[gamepower.py]] `apply(laptop)`; o registro vai em `self._power` e no `gamemode.json` (chave `power`) antes de valer; `_recover` desfaz depois de um fechamento à força. `_ptried` evita tentar de novo na mesma partida.
- WebDark em repouso: o `SelfLean` ([[selflean.py]]) que a Api passa como `lean`.
- Wi-Fi sem picos (`wifi`, começa DESLIGADO: `OPTS_OFF`): `netopt.WifiGame().on()` desliga a varredura de fundo e liga o modo streaming nas placas Wi-Fi conectadas; `off()` no `_extras_off`. Nada gravado (o pedido some com o handle ou se a rede cair). `_wtried` = uma tentativa por partida. Snapshot ganhou `wifi`.
- Segurar apps pesados (`calm`, começa DESLIGADO): [[bgcalm.py]] `BgCalm.tick` a cada volta com o jogo confirmado (`_calm_tick`); pula `_pid_gid` (apps dos GROUPS) e `_sound_pids`. `restore()` no `_extras_off` (com `_lock`; `_calm_tick` também, e o `save` usa `_locked_write`); registro em `gamemode.json` chave `calm`, desfeito no `_recover`. Snapshot ganhou `calm` (nomes). `_game` ganhou `path` (exe completo).
- Resumo no fim: `_peak` (maior RAM liberada) e a duração entram na mensagem do `_end`.
- Snapshot ganhou `opts`, `power` (nome do plano ou None) e `lean` (bool).

`current_game()` devolve o jogo detectado (ou None) para [[usage.py]]; só enxerga jogo com o Modo game ligado.

Api: `gm_state()`, `gm_set(on)`, `gm_rule(gid, rule)`, `gm_preview()`, `gm_opt(key, on)`. Eventos `gm:state`, `gm:toast`, `gm:lean` (este vem do [[selflean.py]]). Tela: [[Modo game]].
