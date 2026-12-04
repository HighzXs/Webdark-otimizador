---
tags: [backend]
arquivo: regtweaks.py
---
# regtweaks.py — ajustes de sistema por registro, fsutil, powercfg e tarefas

15 ajustes em `REG_TWEAKS` (`class RegTweak`), por grupo: Debloat (experiências personalizadas, telemetria do Office, da NVIDIA, Device Census, PowerShell 7), Jogos (painel da Game Bar, Modo Jogo, jogos em janela), Armazenamento (último acesso NTFS, cache de metadados NTFS), Rede (economia de energia da placa), Mouse e teclado (timer global), Energia (suspensão seletiva de USB), CPU e kernel (Power Throttling), GPU (MPO).

- `state(t)`: True/False, ou None se não existe no PC (vira "não existe neste Windows" na tela). `apply(t, on)` -> `(ok, msg)`. `warning_text(t)`.
- Ajuste simples = lista `regs` `(hive, caminho, valor, tipo, ligado, desligado)`; `desligado=None` apaga o valor. Os outros usam `getter`/`setter` (fsutil, powercfg, PowerShell).
- `powercfg /query` sai no idioma do Windows: o parser pega só `0x........`, nunca texto.
- `reboot=True` mostra a etiqueta REINICIAR e avisa no fim.

Entra na mesma lista de [[system.py]] `SYS_TWEAKS`: `systweaks_scan` e `systweak_set` em [[webapi.py]] juntam as duas (campo `group`), então usa os mesmos eventos `sys:state`/`sys:applied`. Tela: card "Ajustes de sistema" em [[Velocidade]] → Desempenho (`paintSys` em pages4.js agrupa por `group`). Pede administrador e ponto de restauração, como os de serviço.

Para criar um ajuste novo: adicione um `RegTweak` em `REG_TWEAKS`.
