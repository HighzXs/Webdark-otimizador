---
tags: [backend]
arquivo: boottime.py
---
# boottime.py: tempo para ligar (medido pelo Windows)

Só leitura. Lê o log `Microsoft-Windows-Diagnostics-Performance/Operational` com `wevtutil qe ... /f:xml` (eventos 100 a 110).

- `read(n=5)`: roda o wevtutil uma vez e devolve `{"ok", "boots", "slow", "msg"}`. Sem admin ou sem boots medidos: `ok=False` com a mensagem.
- `parse(xml)` e `summarize(eventos, n)`: funções puras (dá para testar com XML de exemplo). Evento 100 = boot (`BootTime`, `MainPathBootTime`, `BootPostBootTime`, ms). Eventos 101-110 até 10 min em volta do último boot = quem atrasou (`FriendlyName`/`Name`, `DegradationTime`).
- Horas vêm em UTC no log; `_local` converte para a hora do PC.

Api: `start_boot_times()` → evento `start:boot`. Tela: [[Apps]] (aba Inicialização, cartão `#boot`).
