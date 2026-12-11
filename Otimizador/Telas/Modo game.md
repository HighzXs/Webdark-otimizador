---
tags: [tela]
arquivos: [web/pagesgamemode.js, web/gamemode.css]
---
# Modo game
Menu: Otimização / Modo game (`Pages.gamemode`, tela inteira, sem abas; `current === "gamemode"`). Quando um jogo abre, os apps fora da tela ficam só com a parte que importa (chamada, música) e o resto sai da RAM. Quem decide e mexe é o Python (`Api.gm_*`); a tela só mostra e muda regras.

- **Topo `#gmhero`**: situação (`.gm-st` off/wait/game), "RAM liberada agora" (`freed_mb`, cor de destaque), estimativa sem jogo (soma de `freeable_mb` dos apps em Automático), texto do que faz, linha de status (apps abertos, fora da tela, em chamada, tocando, aviso sem admin), interruptor `#gmsw` (`gm_set`) e `#gmprev` "Ver o que aconteceria agora" (`gm_preview`).
- **Extras `#gmext`** (`paintExtras`, `EXTRAS`): dois interruptores `[data-x=power|lean]` (`gm_opt`): Energia de jogo e WebDark em repouso, com o "Agora: ..." quando estão valendo. O topo também mostra "Energia: X" e "WebDark em repouso" na linha de status.
- **Simulação `#gmplan`**: um cartão por app (Pausa / Alivia / Fica com as partes e MB, ganho, `why`). Simular de novo / Fechar. Não muda nada.
- **Apps `#gmrows`**: linha por app aberto (`#gmr-<id>`): selo do que está aplicado (Aliviado / Parte pausada / Congelado), Na tela / Fora da tela, Em chamada / Tocando, RAM agora, "libera ~X", seletor de regra `.gm-seg` (Automático / Não mexer / Congelar tudo; Congelar tudo pede confirmação com o aviso de mem.GROUPS; desligado no Steam) e "Detalhes": partes por papel (Agora com jogo; sem jogo, o plano da simulação) e o congelar na mão (`[data-a=fnow]` abre a escolha de 15/30/60/120 min, `mem_freeze`; "Descongelar" `mem_unfreeze`). Apps fechados ficam em `#gmclosedbtn` (só a regra). "Descongelar tudo" no cabeçalho da seção.
- **Registro `#gmlog`**: últimos 20 eventos de `gm_state().log`.
- Lê `gm_state()` a cada 2 s só com a tela aberta; ouve `gm:state` e `gm:toast` (vira toast em qualquer tela). Cada bloco só troca o HTML quando muda; o foco volta pelo `data-f`.
- Cliques nos interruptores (`#gmsw`, extras): um por vez (`S.sw`); o interruptor fica `disabled` até o Python responder. `gm_state` que falha 3 vezes seguidas com estado na tela mostra "Não consegui atualizar agora" na linha de status. Ao abrir a tela a simulação (`#gmplan`) começa fechada.
- O registro vem do Python com o mais novo primeiro (deque com `appendleft`): a tela mostra na mesma ordem.
- Teste sem Windows: `tools/uitest/mocks/hardware.js` (cenários em `window.HWS`: `gm: off|on|game|empty`, `fail`, `nulls`).
