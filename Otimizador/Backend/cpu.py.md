---
tags: [backend]
arquivo: cpu.py
---
# cpu.py — clock da CPU

Controla o clock pelo plano de energia ativo (`powercfg`): `read`, `write`, `write_pair`, `activate`, `unhide`, `snapshot`, `snapshot_unlocked`, `apply(min_pct, max_pct, boost, mhz)`, `info`, `live`.

`live()` lê clock e uso pelo PDH (`_live_pdh`, consulta aberta entre chamadas, `PDH_FMT_NOCAP100`) e só usa o PowerShell se o PDH falhar (antes abria um PowerShell a cada 3 s com a aba aberta).

Usado por: Sistema → Energia e clock em [[Otimização]] e pelo [[thermal.py]] (baixar clock quando esquenta).
