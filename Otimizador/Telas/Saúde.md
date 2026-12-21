---
tags: [tela, grupo]
id: protect
js: [web/pages4.js, web/pages5.js, web/pages2.js, web/pagestravadas.js, web/pages.js]
---
# Saúde (`Pages.protect`)

Grupo em `web/pages6.js`.

## Saúde (`health`) — `Pages.health` em pages4.js
Api: `health_scan`, `updates_check`, `repair`. Python: [[health.py]] (`disk_health`, `diagnose`, `sfc`, `dism_restore`, `dism_cleanup`, `chkdsk_scan`, `flush_dns`) e [[system.py]] (`check_updates_and_drivers`). Eventos: `health:*`. Constantes de nível na tela: `LV`, `LV_TEXT`, `PILL`.

## Temperatura (`security`) — `Pages.security` em pages5.js
Api (seção "segurança"): `sec_state`, `sec_open`, `sec_save`, `sec_preset`, `sec_suggest`, `sec_import`, `sec_events`, `sec_procs`. Python: [[thermal.py]] (`Sensor`, `Guard`, `Config`, curvas). Overlay de temperatura: `Api.make_overlay` + `overlay.describe` ([[Utilitários]]). Loop do vigia: `Api._guard_loop`. Eventos: `sec:cfg`, `sec:tick`. O `mount` é assíncrono: mostra "Lendo a temperatura…" e só desenha se a aba ainda for `security` (antes, trocar de aba cedo fazia a Temperatura cobrir a aba nova). O `mouseup` da curva é tirado no `unmount`.

## Processos (`proc`) — `Pages.proc` em pages2.js
Api: `proc_list`, `proc_close`, `bg_list`, `bg_close`. O cartão **Dá para fechar agora** (`loadBg`/`closeBg`, lido ao abrir a aba e no Atualizar) usa [[usage.py]] `closable_now`; `bg_close` só fecha o que o cartão mostrou, pelo `_rec_close`. `refresh` só desenha com `current === "proc"`: `#list` existe também em Apps e Limpeza. Python: [[system.py]] `process_groups`, `close_group`, `PROTECTED_NAMES`.

## Travadas (`travadas`) — `Pages.travadas` em pagestravadas.js
Api: `travadas_state`, `travadas_set`, `travadas_clear`. Python: [[travadas.py]] (`Detector`). Sem eventos: a tela relê a cada 5 s. No menu curto é um item próprio (`travadas`), sem as outras abas.

## Ao vivo e ficha (`live`) — `Pages.live` em pages.js
Processador, memória, disco do C: (uso e MB/s) e ping, com mini gráfico dos últimos 30 pontos (`live` a cada 2 s, `ping` a cada 4 s; param com a janela escondida). Ficha técnica: `specs` → evento `specs` (`system.format_specs`). Vieram do Início em 2026-12-21.
