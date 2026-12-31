---
tags: [backend]
arquivo: limitacoes.py
---
# limitacoes.py

Aba Limitações da tela BIOS. Só leitura.

- `ram_rows`, `disk_rows`, `gpu_verdict`: memória, disco e placa com carga.
- `read()`: limite do Windows ([[Início]], `limite.py`), bateria, plano de energia (máximo, turbo, teto de MHz), PCIe e potência da placa (nvidia-smi).
- `plan_rows`, `parse_gpu`, `verdict`: regras puras, testadas em `tests/test_limitacoes.py`.
- `Runner`: teste com carga (`bench.measure`, 3 s de aquecimento + 12 s, depois `gpu3d.run`). Conta como teste em `Api._testing()`.

Ver [[Hardware e BIOS]], [[webapi.py]].
