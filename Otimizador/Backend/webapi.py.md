---
tags: [backend, ponte]
arquivo: webapi.py
---
# webapi.py — `class Api`

Ponte JS ↔ Python. Todo método público vira `api.<nome>()` no JS. Ver [[Arquitetura]].

## Infra (privado)
`_emit(evento, dados)`, `_throttled(evento, gap)`, `_thread(fn, done=None)`, `_shutdown`, `_guard_loop` (vigia de temperatura), `_tray_start`.
Estado no `__init__`: `_heavy` (trava: leituras pesadas de PowerShell uma por vez), `_scan_last`/`_scan_busy` (varredura dos ajustes de sistema), `_prefs`, `_cancels`, `_found`, `_appx/_progs/_starts/_procs` (resultado da última busca por id), `_cleaners`, `_dups`, `_tweaks`, fila de desinstalação `_uq_*`, `_cfg/_sensor/_guard` (thermal).

## Seções (comentários `# ---- nome`, na ordem do arquivo)
| Seção | Métodos | Tela |
|---|---|---|
| geral | `info`, `set_theme`, `help_state`, `help_save`, `relaunch_admin`, `reveal`, `shrink_self` | global |

`optimize_all()` liga, em thread, os ajustes sem risco (`risk == ""`, não legados, existentes e desligados): os do usuário sempre, os de sistema só com admin; cria ponto de restauração antes do primeiro de sistema e, se ele falhar, liga só os do usuário; pula os de `auto_if` falso e, em notebook (`health.has_battery`), os de `_OPT_BATTERY` (throttle, cpu_perf, pcie_aspm, usb_suspend, nic_power, timer); recusa se já estiver rodando (`_opt_running`). `ping()` mede a conexão TCP com 1.1.1.1:443 (ms ou None).

`hw_scan(fresh=False)` lê o hardware em thread e emite `hw:state` (manda a leitura guardada na hora, se houver; `fresh=True`, do botão "Ler de novo", só manda a nova). `hw_save_report(checks)` abre o diálogo de salvar e grava o .txt. `drv_scan()` / `drv_delete(ids)` (eventos `drv:*`, `drivers.py`), `dock_check()` / `dock_upgrade()` (botão Procurar atualização da Dock). `limits_read()` (evento `lim:state`), `limits_test()` e `limits_cancel()` (evento `lim:test`) são da aba Limitações ([[limitacoes.py]]). `bios_reboot()` reinicia direto na BIOS (só com admin e modo UEFI); não muda nada nela. Ver [[hwcheck.py]].

Moldura própria: `attach(window, frame)`; `win_min()`, `win_max()` (alterna; devolve True se maximizou), `win_close()` (mesmo caminho do X do Windows: `_on_closing`, bandeja ou pergunta), `win_rect()` (também `minw`/`minh`, o mínimo real em pixels, que as bordas do JS respeitam), `win_place(x, y, w, h)` (bordas), `win_refresh()` (a página voltou à vista: `Frame.refresh`). Ver [[winframe.py]].

`info()` devolve `name`, `version`, `admin`, `drives`, `theme`, `history_total` e `pc` (nome do computador, mostrado na barra de topo).
| início (fila) | `home_state`, `home_snooze`, `home_close`, `home_startup`, `quick_clean(keys)`, `optimize_all` | [[Início]] |
| ao vivo e ficha | `live` (também `disk_io` e `t` para a taxa do disco), `ping`, `specs` | [[Saúde]] |
| sem uso na tela | `summary` | — |
| segurança | `sec_state`, `sec_open`, `sec_save`, `sec_preset`, `sec_suggest`, `sec_import`, `sec_events`, `sec_procs`, `make_overlay` | [[Saúde]] |
| bandeja / janela | `attach`, `quit`, `bg_get`, `bg_set`, `autostart_get` (`{available, on}`; `available` só na cópia instalada; sempre ligado, sem `autostart_set` desde a 1.4.6; [[installer.py]]) | [[Configurações]] |
| atualização | `update_check`, `update_check_now`, `update_apply`, `update_auto_get`, `update_auto_set(on)` (`prefs["auto_update"]`, ligado por padrão), `_auto_update` (baixa com `updater.pace`, instala com a janela fora de uso via `_window_in_use`/`winframe.Frame.in_use`; ou em `_shutdown` sem reabrir) | [[Build e release]] |
| rede | `net_*` | [[Otimização]] |
| memória | `mem_scan` e `mem_groups` (RAM por dentro `detail` e `top` vêm de [[memwatch.py]]), `mem_deep` (evento `mem:deep` com a paginação e `mmagent`), `mem_history`, `mem_history_clear`, `mem_mmagent_enable`, `mem_free_options`, `mem_free` (evento `mem:freed`), `mem_free_auto_set` (pref `mem_free_auto`), `mem_alternatives` (programas do catálogo abertos, instalados ou no histórico, com alternativas mais leves), `mem_lower`, `mem_freeze`, `mem_unfreeze`, `mem_pagefile_auto`, `mem_auto_get`, `mem_auto_set` (módulos [[mem.py]] e [[svcopt.py]]; `_freezer` e `_memwatch` no `__init__`, ambos param em `_shutdown`) | [[Otimização]] |
| jogos | `game_scan` (evento `game:scan`), `game_gpu_apply`, `game_gpu_add`, `game_gpu_undo`, `game_refresh_set`, `game_hags_set`, `game_mode_enable`, `game_open` ([[gamecheck.py]]; `self._games` guarda a última varredura) | [[Otimização]] |
| Modo game | `gm_state`, `gm_set`, `gm_rule`, `gm_preview`, `gm_opt(key, on)` (extras `power`/`lean`) ([[gamemode.py]]; `_lean` = [[selflean.py]] criado antes do `_gm`; `_emit` pergunta `_lean.held` antes de mandar; `_playing()`: a varredura da bandeja espera o jogo fechar) | [[Modo game]] |
| uso e recomendações | `usage_state`, `usage_set`, `usage_clear`, `usage_cfg_set`, `rec_state` (traz também `dock`: a dica do dock), `rec_act` (aceita o tipo `dock`), `rec_open_alt` ([[usage.py]] observa, [[recs.py]] decide; `_usage` no `__init__`, `stop()` em `_shutdown`; prefs `usage_on`, `rec_cfg`, `rec_never`, `rec_dismiss`, `rec_notified`, `rec_notify_ts`) | [[Configurações]] (e a fila do [[Início]]) |
| dock (beta) | `dock_state`, `dock_install`, `dock_power(on)`, `dock_set(changes)`, `dock_adopt`, `dock_update`, `dock_remove` ([[dock.py]]); `_dock_promo` alimenta a dica no `rec_state` (`dock`, com `mode` new/adopt) | [[Dock]] |
| saúde | `health_scan`, `updates_check`, `repair` | [[Saúde]] |
| desempenho | `power_*`, `search_index`, `tweaks_list`, `tweak_set`, `systweaks_scan`, `systweak_set`, `trim_enable`, `optimize_disk`, `clock_*` | [[Otimização]] |
| limpeza | `clean_list`, `clean_run`, `extras_info`, `hibernate_off`, `open_cleanmgr`, `dism_cleanup`, `restore_point` | [[Limpeza]] |
| pastas / duplicados / downloads | `dirs_scan`, `dups_scan`, `dups_trash`, `dl_scan` | [[Limpeza]] |
| bloatware | `bloat_scan`, `bloat_remove` | [[Apps]] |
| programas | `progs_scan`, `prog_uninstall`, `progs_uninstall_many`, `progs_queue_skip`, `progs_queue_stop` | [[Apps]] |
| inicialização | `start_scan`, `start_set`, `start_disable_recommended` | [[Otimização]] |
| processos | `proc_list`, `proc_close`, `bg_list`, `bg_close` (cartão "Dá para fechar") | [[Saúde]] |
| arquivos grandes | `scan_files`, `cancel_scan`, `trash` | [[Limpeza]] |

## Abertura leve e memória (2026-12-06)
- `systweaks_scan(force=False)`: reaproveita a leitura de até 2 min; se há cópia em disco ([[Utilitários]], `cache.py`, chave `sysscan`) manda ela na hora com `cached: true` e lê de verdade em seguida. Lê tudo com `regtweaks.batch` (um PowerShell só, prioridade baixa via `bk.ps_low_priority`) dentro de `_heavy`. `_scan_payload()` monta o resultado. `systweak_set` zera `_scan_last`. O JS passa `force=true` depois de aplicar algo (`TW.load(true)`).
- `specs()`: guarda a ficha em `cache.py` (chave `specs`, vale 7 dias, só no mesmo `COMPUTERNAME`).
- `_overlay_create()`: a janelinha da temperatura só nasce quando precisa aparecer (`_overlay_update`); `webapp.on_start` não chama mais `make_overlay`. Escondida desde a abertura custava um WebView2 inteiro (~130 MB de working set).
- `shrink_self()` (`memtrim.py`, ver [[Utilitários]]): solta a RAM de reserva do app e do WebView2. Chamada 25 s depois de abrir, 4 s depois de `win_min`/esconder na bandeja e pelo JS (60 s parado ou janela escondida, `core.js`). Devolve MB liberados.

Arquivo grande (~1100 linhas): abra só a seção que interessa (busque o comentário da seção).

- Apps > Sem uso: `progs_idle_scan` → evento `idle:list` ([[Apps]], módulo `lastuse.py`). Ids `u<n>` no mesmo `_progs` da aba Programas instalados (`prog_uninstall`).
- Histórico de uso com temperatura: `usage.Observer(..., thermal.QuickTemp(self._sensor).read)`. `rec_act` aceita o tipo `hot`.
- Bandeja: a varredura de lixo automática (`_quiet_scan`, a cada `scan_minutes`) é pulada enquanto o Modo game detecta um jogo (2026-12-10).

- Relatório de bug: `bug_report`, `bug_discord`, `bug_jslog` ([[bugreport.py]]).
