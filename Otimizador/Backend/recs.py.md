---
tags: [backend]
arquivo: recs.py
---
# recs.py — recomendações

Funções puras em cima de [[usage.py]] `stats`. `recommend(st, cfg, live, startup, catalog, now, total_mb, never, dismissed)` devolve até 6 dicas, as que tiram mais RAM primeiro. Quem lê o PC e junta tudo é `Api.rec_state` ([[webapi.py]]).

| Tipo | Quando | Ações |
|---|---|---|
| `heavy` | enquanto joga (≥ 10 min de dados), média ≥ max(400 MB, 4% da RAM) ou CPU ≥ 6%; ignora o que esteve em foco jogando (é o jogo) | `close` (só se aberto e não em foco), `alt`, `dismiss`, `never` |
| `forgotten` | aberto ≥ 4 h, sem foco há ≥ 4 h, ≥ max(300 MB, 3%); fora `BACKGROUND_OK` (Spotify, Discord, Steam, Teams…) | `close`, `alt`, `dismiss`, `never` |
| `procs` | ≥ 25 processos e ≥ 1,5 GB (navegador) | `alt`, `dismiss`, `never` (sem fechar: perde as abas) |
| `startup` | item da chave Run ligado, pouco foco na semana (`low_min_week`, padrão 10 min), só depois de `min_days` (padrão 7) e de `max(2, min_days//2)` dias com uso | `startup_off` (desfaz com `startup_on`), `dismiss`, `never` |

- Limites do usuário em `rec_cfg` (`cfg_from`: dias 3–30, minutos 1–120). Dispensar esconde 14 dias (`rec_dismiss`); "nunca sugerir" fica em `rec_never`.
- `pick_notify`: aviso pequeno, no máximo 1 a cada 24 h, só dica ≥ 300 MB ainda não avisada. A tela chama `rec_act(id, "seen")` ao mostrar.
- `startup` usa só `startup.list_startup_fast()` (chaves Run). Itens de pasta Inicializar (atalho .lnk), tarefas e serviços ficam de fora por enquanto. `exe_of_command` tira o .exe da linha; `GENERIC_HOSTS` (cmd, rundll32…) é ignorado.
- **Catálogo de alternativas** (fase 2): `alternatives.json` ao lado do programa (no build entra com `--add-data "alternatives.json;."`). Formato: `{"apps": {"spotify.exe": {"name": "Spotify", "alts": [{"name", "url", "badge": "oficial|aberto|terceiros", "why", "how"}]}}}`. Sem o arquivo, `alts` vem vazio. `Api.rec_open_alt(exe, index)` abre só URL https do catálogo; o app nunca baixa nem instala.
