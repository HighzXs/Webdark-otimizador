---
tags: [tela]
id: settings
js: [web/pages.js, web/pages5.js]
---
# Configurações (`Pages.settings`)

**JS**: `web/pages.js` → `Pages.settings` (tema). O bloco "modo segundo plano" vem de `web/pages5.js`.

| O quê | Api ([[webapi.py]]) | Onde fica |
|---|---|---|
| Ponto de restauração (`#restore`, veio do Início) | `restore_point` | `backend.create_restore_point` |
| Tema (cor de destaque e fonte; blur e brilho saíram no visual preto chapado) | `set_theme` | `THEME_DEFAULT`, `applyTheme`, `saveTheme` em [[core.js]]; variáveis CSS em [[CSS]] |
| Segundo plano / bandeja | `bg_get`, `bg_set` | `Api._tray_start`, [[Utilitários]] tray.py |
| Abrir com o Windows (1ª linha do bloco "Segundo plano" em `web/pages5.js`; só o selo Ligado, sem interruptor desde a 1.4.6) | `autostart_get` | [[installer.py]] (`autostart_on`, `ensure_autostart`): entrada em `HKCU\…\Run` com `--autostart`, que abre escondido na bandeja |
| Atualizar sozinho (interruptor `#s-upd`, 2ª linha do bloco "Segundo plano") | `update_auto_get`, `update_auto_set` | [[updater.py]] (`load`, `pace`), ver [[Build e release]] |
| Recomendações: ligar a observação (opt-in com aviso), limites (dias de espera, minutos de "pouco uso"), "Ver o que guardei", "Apagar histórico", lista "Nunca sugerir" (`#rc-box`, bloco de `web/pagesrecs.js`, que envolve `Pages.settings.mount` depois do `pages5.js`) | `usage_state`, `usage_set`, `usage_clear`, `usage_cfg_set`, `rec_act(… "unnever")` | [[usage.py]], [[recs.py]] |
| Sair de vez | `quit` | `Api.quit`; evento `confirm_close` ao fechar a janela |

**Falhas (2026-12-11)**: "Procurar agora" e "Criar agora" voltam ao normal mesmo se o Python der erro (antes ficavam travados em "Procurando…"). A versão (`#setver`) se atualiza em `Pages.settings.info()` se a tela abriu antes do `info`. Recomendações: o interruptor aceita Espaço/Enter, ignora clique repetido enquanto salva e o foco volta ao campo depois de redesenhar; `usage_state` vazio mostra "Não consegui ler esta parte agora".
