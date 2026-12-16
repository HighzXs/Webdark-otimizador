---
tags: [backend]
arquivo: dock.py
---
# dock.py: a Lumina dentro do WebDark

Lumina é a dock e barra do topo, escrita em Rust: fork do ArcDockWin de claudsondouglas (MIT, `dock/LICENSE-Lumina.txt`). Código em https://github.com/HighzXs/Lumina (pasta local `Desktop/Lumina`, com o vault próprio em `vault/`). Este módulo instala, liga, desliga, atualiza, remove e muda as opções. Tela: [[Dock]]. Métodos da Api: `dock_state`, `dock_install`, `dock_power(on)`, `dock_set(changes)`, `dock_adopt`, `dock_update`, `dock_remove` ([[webapi.py]]).

- **Pacote**: pasta `dock/` (`lumina.exe`, `version.txt`, `LICENSE-Lumina.txt`, `config/*.txt`). O build leva tudo com `--add-data "dock;dock"` ([[Build e release]]). O `selftest` confere `res["dock"]`.
- **Onde fica**: programa e `versao.txt` em `%LOCALAPPDATA%\Programs\Lumina`, opções em `%APPDATA%\Lumina`. Sem administrador.
- **Instalar** (`install`): copia o exe (nunca troca por versão mais velha), traz as opções do ArcDockWin (`_copy_old_config`), cria as que faltam, força `auto_update=0` e, numa instalação nova, `autostart=0`.
- **Atualizar sozinho** (`maintain`): chamado por `Api._dock_maintain` na abertura e a cada 6 h, separado da versão do WebDark; espera se há jogo aberto. Migra o ArcDockWin, depois pega a versão mais nova entre o release de `HighzXs/Lumina` (anexo `lumina.exe`, tag `vX.Y.Z`, SHA-256 do GitHub obrigatório, via `updater.check/download`) e a do pacote; fecha, troca e reabre se estava aberta. Só mexe em quem já tem a dock. `outdated()` = instalada com versão menor que `dock/version.txt`.
- **Migração do nome antigo** (`migrate`): ArcDockWin em `Programs\ArcDockWin` vira Lumina sem perguntar, uma vez só (marca `%APPDATA%\Lumina\migrado.txt`): opções, apps fixados, abrir com o Windows e estado aberto/fechado. O programa e as opções antigas ficam onde estão, sem uso. `previous()` diz se ainda há uma dock a trocar.
- **Adotar** (`existing_elsewhere`, `adopt`): acha `lumina.exe` ou `arcdockwin.exe` fora das pastas padrão (processo ou chave Run) e passa para o do WebDark. Não apaga o exe antigo.
- **Opções** (`OPTIONS`, `read_options`, `apply`): `chave=valor`; `mode "on"` = ligado se a chave não existe (como o dock lê), `"1"` = só liga com 1. O dock guarda tudo na memória e regrava o arquivo inteiro a cada mudança dele, então `apply` só mexe nos arquivos com o dock fechado: fecha, grava, abre de novo. `set_autostart` grava `autostart` e a chave `HKCU\...\Run\Lumina`.
- **Fechar** (`stop`): WM_CLOSE na janela de classe `Lumina` (ou `ArcDockWin`, a antiga) (é o "Sair" do menu dele). O vigia (`--guard <pid>`, mesmo exe) devolve a barra de tarefas do Windows. Matar à força faz o vigia **reabrir** o dock se ele tinha mais de 1 min de vida, então a força é só o último recurso e depois pede-se para fechar de novo o que o vigia reabriu.
- **Abrir** (`start`): `explorer.exe <exe>`, para o dock rodar com o nível normal do usuário mesmo se o WebDark estiver como administrador. `_launch` existe para os testes trocarem.
- `state()` também traz `transparency_off` (`EnableTransparency` = 0) e `win11` (build >= 22000). O pacote `dock/config/settings.txt` vem com os módulos Claude e Codex da barra desligados.
- **Recomendação**: `Api._dock_promo` ([[recs.py]] cuida das outras). Id `dock:lumina`, dispensa e "nunca" usam `rec_act` como as demais.
- Regras do projeto original: não rodar dois otimizadores de vidro/animação ao mesmo tempo (o dock desliga a animação nativa de minimizar durante a dele).
