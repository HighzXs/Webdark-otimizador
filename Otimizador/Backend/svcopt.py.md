---
tags: [backend]
arquivo: svcopt.py
---
# svcopt.py — serviços que dá pra desligar

**Só desfazer.** Desligar serviços saiu do app em 2026-11-15 (serviço parado em Manual não gasta nada, e desligar quebrava impressora, VPN, Xbox). O cartão "Desfazer ajustes antigos" e a Api `mem_legacy_undo` saíram na 1.4.6: o módulo não é mais chamado pela Api.

Atenção: desativar serviços **voltou** na interface nova. A tela Privacidade oferece os ajustes de `system.py` `SYS_TWEAKS` (vários põem o serviço em Desativado, incluindo Spooler e Windows Search, como risco alto), por decisão do usuário em 2026-12-04.

- `TITLES`: nome do serviço → título que aparecia no app.
- `disabled_by_app`: serviços que o app desligou (estão em `%APPDATA%\FaxinaVarzea\services.json`) e continuam desligados.
- `restore_all`: volta cada um ao tipo de início guardado (`sc config`, inclusive "automático atrasado"). Precisa de administrador.
