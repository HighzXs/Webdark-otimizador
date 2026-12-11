---
tags: [tela, grupo]
ids: [fps, input, system, mem, net, storage, privacy]
js: [web/pagestweaks.js, web/pages4.js, web/pagesnet.js, web/pagesmem.js, web/pagesgame.js, web/pages6.js]
---
# Telas de otimização (FPS, Input Lag, Sistema, Memória, Rede, Armazenamento) e Privacidade

Menu em seções desde a UI nova (2026-12-04): **Otimização** = FPS, Input Lag, Sistema, Memória, Rede, Armazenamento, BIOS; **Sistema** = Limpeza, [[Apps]], Privacidade, [[Saúde]]. Grupos com abas em `web/pages6.js`; ids de aba são únicos no app (o `OWNER` e as dicas da [[Ajuda]] usam o id).

| Menu (id) | Abas (id → objeto) |
|---|---|
| FPS (`fps`) | Ajustes (`fpsadj` → `Pages.fpsadj`), Verificação (`game` → `Pages.game`) |
| Input Lag (`input`) | sem abas: `Pages.input` |
| Sistema (`system`) | Ajustes (`sysadj`), Energia e clock (`power` → `Pages.power` em pages4.js) |
| Memória (`mem`) | Uso e programas (`mem` → `Pages.memuse` em pagesmem.js), Ajustes (`memadj`) |
| Rede (`net`) | Conexão (`net` → `Pages.netconn` em pagesnet.js), Ajustes (`netadj`) |
| Armazenamento (`storage`) | sem abas: `Pages.storage` (ajustes + painel "Disco do sistema": TRIM e otimizar o C:) |
| Privacidade (`privacy`) | sem abas: `Pages.privacy` |
| BIOS (`bios`) | [[Hardware e BIOS]] (`web/pagesbios.js`) |

## Telas de ajustes — `TW` em web/pagestweaks.js
`TW.screen(screen, título, legenda)` cria a tela. Junta `tweaks_list` (HKCU, sem admin, [[tweaks.py]]) e `systweaks_scan` → evento `sys:state` ([[system.py]] `SYS_TWEAKS` + [[regtweaks.py]] `REG_TWEAKS`). Cada item traz `screen` (em que tela fica), `group` (painel) e `risk` ("", "medio", "alto"); `ORDER` dá a ordem dos grupos. Cada grupo é uma linha em duas colunas (`.tw-grp`: rótulo com "X de Y ligados" e resumo de risco à esquerda, cartão com as linhas à direita). `TW.watch(fn)` avisa outras telas quando o estado muda (o [[Início]] usa para a nota).
- Linha: nome, etiquetas (Risco médio, Risco alto, Reiniciar), explicação, "O que muda e o que pode dar errado" (abre o `warning` do Python) e interruptor. Item `available: false` = "Não existe neste PC".
- Cabeçalho: "X de Y aplicados" com barra de segmentos (`.segs`), um segmento por ajuste.
- Ajuste de sistema: pede admin (`needAdmin`), confirma com o aviso (vermelho se risco alto), `systweak_set` → `sys:applied`. O primeiro cria ponto de restauração (no Python).
- `sys:*` não tem dono no `OWNER`: os handlers só desenham se uma tela de ajustes está aberta (`active`). `perf:log`/`perf:opt_done` são de `["power", "storage"]`.
- Ajuste novo: só no Python (com `screen`, `group`, `risk`); a tela pega sozinha. Painel novo: acrescente em `ORDER` e `GICON`.
- Respostas ruins (2026-12-11): `tweaks_list` com erro ou `null` conta como lista vazia e `sys:state` sem `items` como `[]` (antes "Lendo este PC…" para sempre, também na nota do Início). Tela sem nenhum ajuste mostra "–" no anel. "Otimizar o C: agora" mostra "Otimizando o C:…" e destrava se `optimize_disk` recusar. Coluna de subtemas a 216 px abaixo de 860 px de largura (a 204 px "Armazenamento" quebrava no meio). Mocks: `tools/uitest/mocks/otimizacao.js`.

## Energia e clock (`power`) — `Pages.power` em pages4.js
| O quê | Api ([[webapi.py]]) | Python |
|---|---|---|
| Plano de energia, timeouts | `power_info`, `power_set`, `power_quick`, `power_timeouts` | [[health.py]]: `power_plans`, `set_power_plan`, `ensure_plan`, `set_timeouts` |
| Clock da CPU | `clock_info`, `clock_apply`, `clock_live` | [[cpu.py]] |

Evento: `perf:clock` (também desenha os presets; os nomes vêm com emoji, "Voltar ao padrão" acha o "Normal" por `presetKey`). Troca de plano é uma por vez (`S.switching`). TRIM e otimizar disco (`trim_enable`, `optimize_disk`, eventos `perf:log`, `perf:opt_done`) ficam em Armazenamento.

## Memória → Uso e programas (`mem`) — `Pages.memuse` em pagesmem.js
Cartões: Memória agora (barra por dentro: em uso, comprimida, cache, livre; estado ok/apertada/faltando; memória confirmada e leituras do disco por falta de RAM), Liberar memória (`#m-free`: botões leve / para jogar / tudo como o RAMMap, "Escolher etapas", interruptor "Liberar sozinho durante jogos"; Api `mem_free*`, evento `mem:freed`), Quem mais usa agora (`#m-top`, botão para Saúde → Processos), Quando a RAM apertou (`#m-hist`, Api `mem_history`, recarrega a cada 1 min; inclui "Crescendo sem parar" = possível vazamento), Programas em segundo plano (baixar prioridade, congelar, congelar sozinho ao jogar), Trocar por versões mais leves (`#m-alt`, Api `mem_alternatives`, desenha com `window.rcAltHtml` de pagesrecs.js; abrir site = `rec_open_alt`), Arquivo de paginação (status + voltar ao automático), Compressão de memória (`#m-mma`, só religa; precisa de admin para ler). Estilos em `web/mem.css` (`mb-*`, `mt-*`, `mh-*`, `mf-*`). O cartão "Desfazer ajustes antigos" saiu na 1.4.6. Api (seção "memória"): `mem_*`. Python: [[mem.py]] e [[memwatch.py]]. Eventos: `mem:deep`, `mem:auto`. Atualiza a lista de programas a cada 10 s enquanto a aba está aberta. Leitura que falha (`take()`) mantém a anterior; sem nenhuma, cada cartão diz "Não consegui ler…" (`S.err`, `S.freeErr`, `S.histErr`, `S.altErr`) e as outras leituras seguem. "Liberar" destrava sozinho se `mem:freed` não chegar em 1 min. Teste sem Windows: `tools/uitest/mocks/hardware.js`.

## Rede → Conexão (`net`) — `Pages.netconn` em pagesnet.js
Estado local `S` dentro do objeto. Api (seção "rede"): `net_scan`, `net_dns_test`, `net_dns_set`, `net_dns_reset`, `net_tx_reset`, `net_delivery_set`, `net_apps`, `net_limit`, `net_unlimit`, `net_drivers`, `net_driver_updates`, `net_driver_search`, `net_open`, `net_repair`. Python: [[netopt.py]]. Eventos: `net:*`.
- **Bug "cartões somem ao voltar pra aba Rede" (corrigido)**: `current_dns` ([[netopt.py]]) devolvia `servers` como `{"value": [...], "Count": n}` (o PowerShell 5.1 embrulha arrays em propriedade calculada). `paintDns` fazia `.join` nisso e dava TypeError, mas só depois da primeira leitura, então a primeira abertura funcionava e a volta à aba deixava o cartão DNS vazio (antes do `paintAll`, o erro abortava o `mount` e sumia tudo). Agora o Python normaliza para lista e o JS aceita as duas formas. Efeito colateral: `in_use` do benchmark de DNS passa a funcionar.
- **Cache da aba Rede**: `S.scan` guarda a última leitura. `paintAll` repinta todos os cartões a partir dele (cada um isolado); `load` troca o cache só se a leitura der certo e se destrava sozinho após 45 s. Ao voltar de minimizado (`visibilitychange`) repinta do cache e recarrega se passou de 30 s. `makeGroup.open` em core.js não deixa um erro no `mount` impedir o `show`.
- **Falhas e esperas (2026-12-11)**: `net_scan` que falha sem cache deixa `S.scanErr` (Wi-Fi com "Tentar de novo" `#n-retry`, Entrega e DNS com aviso). Teste de DNS e busca no Windows Update aceitam um clique por vez e destravam sozinhos se o evento não chegar (60 s e 3 min); o `busy(-1)` só sai se o clique tinha pedido. Datas dos drivers em dd/mm/aaaa.
- **Sinal do Wi-Fi sem Localização**: `netopt.wifi_info` devolve `status: "blocked"` (WlanQueryInterface erro 5). O Windows novo só libera a % do sinal com a Localização ligada, nem o administrador adianta, e `netsh wlan` e o WMI (`MSNdis_80211_ReceivedSignalStrength`) falham igual. `paintWifi` mostra então só uma nota discreta e a velocidade do adaptador (`LinkSpeed`). Não há contorno honesto; o app não liga a Localização por conta própria.

## FPS → Verificação (`game`) — `Pages.game` em pagesgame.js
Frase no topo com quantas coisas tiram FPS; painel "Precisa de atenção" (vermelho/amarelo) e "O resto". Cada item é uma linha (ponto de status, título, explicação, botões à direita), feita por `item(lv, título, texto, botões)`. Api `game_*`, Python [[gamecheck.py]], evento `game:scan` (dono `game` no `OWNER`). Troca de taxa do monitor pergunta "Manter?" com contagem regressiva e volta em 15 s sem resposta (fecha a pergunta pelo botão Voltar, para soltar o Esc). Erro do Python durante a verificação (evento `error`) para a espera e mostra "Não consegui verificar agora" com "Tentar de novo" (`S.failed`); botões que dão erro viram aviso (`act`).
