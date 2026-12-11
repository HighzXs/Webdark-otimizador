---
tags: [backend, rede]
arquivo: netopt.py
---
# netopt.py — rede

| Recurso | Funções / constantes |
|---|---|
| DNS | `DNS_SERVERS` (11: Cloudflare, Google, Quad9, OpenDNS, AdGuard, CleanBrowsing, NextDNS, Quad9 sem bloqueio, AdGuard sem filtro, Comodo Secure, Cloudflare Segurança), `TEST_NAMES`, `dns_query_ms`, `dns_benchmark`, `current_dns`, `set_dns`, `reset_dns` |
| Wi-Fi e adaptadores | `wifi_info`, `adapters_info` (traz só a potência de transmissão fora do `DefaultDisplayValue`), `reset_tx_power` (só volta ao padrão; mudar a potência saiu do app) |
| Otimização de Entrega | `DO_POLICY`, `delivery_state`, `delivery_set` (o ajuste `do_p2p` de [[regtweaks.py]] embrulha as duas) |
| Limite de banda por programa (QoS) | `QOS_PREFIX` (`"WebDark - "`), `net_apps`, `qos_list`, `qos_limit`, `qos_remove`, `_SKIP` |
| Drivers | `net_drivers`, `driver_updates` |
| Reparos | `repair_renew`, `repair_reset`, `repair_all` |
| Wi-Fi sem picos (usado pelo [[gamemode.py]]) | `WifiGame.on()`/`off()`: `WlanSetInterface` opcodes 2 (background scan = 0) e 3 (media streaming = 1) nas placas conectadas |

Tela: Rede em [[Otimização]] (`web/pagesnet.js`).
