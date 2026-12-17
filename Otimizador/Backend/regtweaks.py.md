---
tags: [backend]
arquivo: regtweaks.py
---
# regtweaks.py — ajustes de sistema por registro, powercfg, bcdedit, rede e tarefas (admin)

44 ajustes em `REG_TWEAKS` (`class RegTweak`). Campos que a interface lê (via `systweaks_scan` em [[webapi.py]]):

- `screen`: aba da tela nova (`fps`, `input`, `system`, `mem`, `net`, `storage`, `privacy`); `group`: bloco dentro da aba.
- `risk`: `""`, `"medio"` ou `"alto"`. `warning_text` começa com a linha `RISCO ALTO.` ou `RISCO MÉDIO.`.
- `only_if`: função `() -> bool`; `False` = o ajuste nem entra na varredura (`mem_compress` só com 16 GB de RAM ou mais).
- `auto_if`: função `() -> bool`; `False` = o ajuste não entra nas ações em lote ("Otimizar tudo" e "Aplicar os sem risco"), mas aparece para ligar à mão. `mpo` (nunca), `paging_exec` (só 16 GB+), `ntfsmem` (só acima de 4 GB). A Api manda `auto` em cada item da varredura (`Api._auto_ok`, que também tira os de bateria em notebook).
- `reboot`, `hdd_warning`, `legacy` como antes. Legados desde 2026-12-10: `input_queue` (gravava 20, o padrão é 100: diminuía a fila) e `perf_counters` (quebrava o vigia e o clock do app). Só aparecem aplicados, para desfazer.

| Aba (`screen`) | Ajustes |
|---|---|
| privacy | tailored, census, telem_policy, feedback, input_collect, wpbt, office_telem, nvidia_telem, ps7_telem, settings_home |
| fps | gb_welcome, gamemode, windowed, game_prio, hags, tdr, mpo, gpu_msi, gpu_affinity |
| input | timer, dyntick, hpet, input_queue |
| system | usb_suspend, pcie_aspm, throttle, core_park, cpu_perf, spectre, hvci, perf_counters |
| mem | paging_exec, mem_compress |
| net | nic_power, net_throttle, do_p2p, ipv6_off, tcp_autotune, rsc, nagle |
| storage | lastaccess, ntfsmem, prefetch, no8dot3 |

- 2026-12-14: todo ajuste que grava registro por `_write`/`_delete` desfaz para o valor anterior (`tweakstore.restore`), menos `windowed`. Novo: `bsod_info` (tela `system`, nunca em lote).
- `state(t)`: True/False, ou None se o recurso não existe no PC ("não existe neste Windows"). Leitura que falha por falta de administrador devolve False, nunca None. `apply(t, on)` -> `(ok, msg)`.
- Ajuste simples = lista `regs` `(hive, caminho, valor, tipo, ligado, desligado)`; `desligado=None` apaga o valor. Os outros usam `getter`/`setter`.
- **Valor anterior**: powercfg (`core_park`, `cpu_perf`, `pcie_aspm`, via `_pc_tweak`), `tcp_autotune`, `gpu_msi` e `hpet` guardam o que o PC tinha antes do 1º apply em `%APPDATA%\FaxinaVarzea\tweak_prev.json` (`tweakstore.py`, veja [[Utilitários]]) e restauram ao desfazer. Sem valor guardado usam o padrão indicado (core parking 10/10, EPP 33, ASPM 1/2; MSI: apagar; autotuning: não mexe).
- `powercfg /query` sai no idioma do Windows: o parser pega só `0x........` (os dois últimos são AC e DC). `bcdedit /enum {current}` precisa de admin (sem admin o estado vira False). `dyntick`/`hpet` mexem no BCD.
- `windowed` lê e escreve a string `k=v;k=v;` de `DirectXUserGlobalSettings` e mexe só em `SwapEffectUpgradeEnable` (preserva `AutoHDREnable` etc.).
- `hvci` (risco alto): estado = `Enabled==0`, ou valor ausente e Win32_DeviceGuard sem o serviço 2 rodando; recusa ligar se estiver travado (`Locked=1` ou política em `Policies\...\DeviceGuard`). `spectre` (risco alto): `FeatureSettingsOverride/Mask=3`.
- `perf_counters` (risco alto) quebra o `cpu.py` (clock) e o `thermal.py` (vigia de temperatura), que leem `Win32_PerfFormattedData_*`.

Leitura em lote: os getters que dependem do PowerShell (`nic_power`, `mem_compress`, `ipv6_off`, `rsc`, `census`, ids da GPU) usam `_pread(chave, script)`. Dentro de `with batch(extra) as pre:` todos os scripts de `_BATCH` (mais os de `extra`, ex. serviços e tipo do disco de [[system.py]]) rodam num PowerShell só e `_pread` devolve a resposta pronta; fora do `batch` roda o script sozinho como antes. Mesmo resultado nos 44 ajustes (conferido), uns 25% mais rápido e um processo em vez de ~10. Usado por `systweaks_scan` e `optimize_all`.

Entra na mesma lista de [[system.py]] `SYS_TWEAKS`: `systweaks_scan` e `systweak_set` juntam as duas (campos `group`, `screen`, `risk`, `reboot`), com os mesmos eventos `sys:state`/`sys:applied`. Pede administrador e ponto de restauração.

Para criar um ajuste novo: adicione um `RegTweak` em `REG_TWEAKS` com `screen` e `group`.
