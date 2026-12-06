---
tags: [backend]
arquivo: hwcheck.py
---
# hwcheck.py: hardware e BIOS (só leitura)

Usado pela tela [[Hardware e BIOS]] via `hw_scan`, `hw_save_report` e `bios_reboot` da [[webapi.py]].

- `read()`: um único PowerShell (uns 7 s, sem administrador) que devolve placa (`board`), BIOS (`bios`: fabricante, versão, data, modo UEFI/Legacy por `GetFirmwareType`, Secure Boot pelo registro, TPM), processador, memória (pentes, slots, velocidade nominal e configurada, DDR3/4/5), placas de vídeo (VRAM pelo registro da classe de vídeo, porque `AdapterRAM` para em 4 GB), discos (qual tem o C:), Resizable BAR (`nvidia-smi`; None sem NVIDIA) e `laptop` (PCSystemType 2). Campo que falha vem vazio ou None; nunca levanta erro.
- TPM: sem admin usa o nome do dispositivo PnP como pista; com admin, a consulta CIM `Win32_Tpm`.
- `report_text(data, checks)`: texto do relatório (gravado em UTF-8 com BOM para o Bloco de Notas mostrar acentos).
- A [[webapi.py]] completa `laptop` com `psutil.sensors_battery()`.

Nada aqui muda o sistema.
