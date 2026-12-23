---
tags: [backend]
arquivo: svcopt.py
---
# svcopt.py — serviços que dá pra desligar

**Só desfazer.** Desligar serviços saiu do app em 2026-11-15 (serviço parado em Manual não gasta nada, e desligar quebrava impressora, VPN, Xbox). O cartão "Desfazer ajustes antigos" e a Api `mem_legacy_undo` saíram na 1.4.6: o módulo não é mais chamado pela Api.

Atenção: desativar serviços **voltou** na interface nova. A tela Privacidade oferece os ajustes de `system.py` `SYS_TWEAKS` (vários põem o serviço em Desativado, incluindo Spooler e Windows Search, como risco alto), por decisão do usuário em 2026-12-04. Desde 2026-12-14 a pessoa escolhe na hora entre "Só parar (Manual)" e "Desativar" (só onde o serviço hoje liga sozinho: `system.can_manual(t, states)`; `apply_tweak(..., manual=True)`, Api `systweak_set(key, on, mode)`); a escolha fica em `tweakstore` (`svcmode:<key>`) para o ajuste aparecer como aplicado. "Otimizar tudo" e "Aplicar os sem risco" seguem desativando.

- `TITLES`: nome do serviço → título que aparecia no app.
- `disabled_by_app`: serviços que o app desligou (estão em `%APPDATA%\FaxinaVarzea\services.json`) e continuam desligados.
- `restore_all`: volta cada um ao tipo de início guardado (`sc config`, inclusive "automático atrasado"). Precisa de administrador.
- `edit_orig()` / `forget(nomes)`: único jeito de mudar `services.json` (ver `jsonfile.py` em [[Utilitários]]). Sem guardar o original, `system.apply_tweak` não mexe no serviço.
