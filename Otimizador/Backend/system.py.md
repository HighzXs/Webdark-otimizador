---
tags: [backend]
arquivo: system.py
---
# system.py — ajustes de serviço, disco, processos, updates

| Recurso | Funções |
|---|---|
| Ajustes de serviço (admin, com aviso) | `class SysTweak`, `SYS_TWEAKS`, `service_states`, `tweak_state`, `warning_text`, `apply_tweak` |
| Disco | `system_disk_kind`, `trim_status`, `enable_trim`, `optimize_mode`, `optimize_drive` |
| Processos | `class ProcGroup`, `PROTECTED_NAMES`, `_is_protected`, `process_groups`, `close_group` |
| Downloads antigos | `downloads_dir`, `old_downloads` (`progress(pastas, achados, pasta)`) |
| Updates e drivers | `pending_updates`, `old_drivers`, `check_updates_and_drivers` |
| Ficha do PC | `format_specs`, `_RAM_TYPE` |

`close_group(g, force=False)`: pede para as janelas fecharem (WM_CLOSE) e só encerra o que não tem janela. Se uma janela continua aberta (pergunta de salvar), para e avisa; `Api._close_group` força se a pessoa fechar de novo em até 1 minuto.

## SysTweak
Campos novos: `group` (padrão "Serviços"), `screen` (aba da tela nova), `risk` (`""`, `"medio"`, `"alto"`), `reboot`. `legacy=True` = saiu do app, só aparece aplicado para desfazer (hoje nenhum).

15 ajustes: telemetry (só DiagTrack), wappush, sysmain (mem), wsearch (risco alto), remote_reg, wer, spooler (risco alto), fax, retaildemo, maps, geo, dusm, netbios (lmhosts), fileshare (LanmanServer), edge_update. `scard` e `xbox_demand` saíram em 2026-12-10: ligar e desligar gravavam o mesmo `Manual`, que já é o padrão do Windows.

`apply_tweak(t, on)`: ao aplicar guarda o tipo de início de cada serviço em `%APPDATA%\FaxinaVarzea\services.json` (comum à beta; o mesmo do [[svcopt.py]]: `start` e `delayed`), só se ainda não estiver guardado e o modo atual não for um dos `on_ok`. Ao desfazer volta ao guardado (inclusive automático atrasado, `sc config ... start= delayed-auto`) e só usa `off_modes` se não houver nada guardado. Serviço que não existe no Windows é pulado. Quem "desfaz tudo" por [[svcopt.py]] (`restore_all`) também restaura esses.

Telas: [[Otimização]], [[Saúde]], [[Limpeza]], [[Início]]. Lista junto com os ajustes de [[regtweaks.py]].
