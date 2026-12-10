---
tags: [backend]
arquivo: memwatch.py
---
# memwatch.py — RAM por dentro e vigia de apertos

Usado pela aba Memória → Uso e programas ([[Otimização]]) via `mem_scan`, `mem_deep`, `mem_history*`, `mem_mmagent_enable` da [[webapi.py]]. Só leitura, exceto religar a compressão e o **Liberar memória** (pedido do Davi em 10/dez, voltou de forma manual e explicada; o "limpar RAM" antigo tinha saído do [[mem.py]]).

| Parte | O quê |
|---|---|
| Contadores | `Counters` (PDH com `PdhAddEnglishCounterW`, nomes em inglês porque o Windows em português traduz os contadores). `COUNTERS`: cache (standby core/normal/reserve), livre, modificada, confirmada, limite, `Pages Input/sec` (leituras do disco por falta de RAM), uso da paginação. Uma consulta só, `counters()` |
| Por dentro | `breakdown()`: em uso, comprimida (`_compressed_bytes`, processo "Memory Compression"), cache, livre, confirmada e %, leituras/s, `level` (`ok`/`alta`/`critica`), `pdh` (False = contadores indisponíveis, a tela mostra só o uso) |
| Quem mais usa | `top_ram(n)`: soma RSS e memória privada por nome de processo (`_by_name`); `WINDOWS_PARTS` ganham a etiqueta "Windows" |
| Vigia | `PressureWatch(game_fn)`: thread de 15 s (PDH) e lista de processos a cada 1 min. Aperto = 2 leituras seguidas fora de `ok`; fecha com 2 leituras `ok`. Guarda pior momento, jogo (Modo game ou programa da frente numa pasta de jogos) e os 4 que mais usavam em `%APPDATA%\FaxinaVarzea\mem_pressure.json` (30 apertos, 14 dias). `leaks()`: +400 MB e +50% em 30+ min subindo em 80% das leituras. Criado no `__init__` da Api, `stop()` em `_shutdown` |
| Liberar memória | `free_memory(ações)`: o menu Empty do RAMMap. `FREE_ACTIONS`/`FREE_ORDER`: `working_sets` (2), `system_ws` (`SetSystemFileCacheSize(-1,-1)` com SeIncreaseQuotaPrivilege), `modified` (3), `standby_low` (5), `standby` (4), via `NtSetSystemInformation(80, cmd)` com SeProfileSingleProcessPrivilege (`_enable_privilege`; só admin). `FREE_PRESETS`: leve, jogo, tudo. Uma por vez (`_free_lock`) |
| Liberar sozinho | `PressureWatch._auto_free`: como o ISLC, com `mem_free_auto` ligado (prefs, só admin): lista livre < `free_mb` e cache > 1 GB, só com jogo (padrão), no máximo a cada 5 min, preset `jogo` (nunca working sets). Contagem em `report()["auto"]` |
| Compressão | `mmagent_info()` (Get-MMAgent, só admin) e `mmagent_enable("compression"|"combining")`: só religa, nunca desliga |
