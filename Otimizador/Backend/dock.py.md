---
tags: [backend]
arquivo: dock.py
---
# dock.py: o ArcDockWin dentro do WebDark

Instala, liga, desliga, atualiza e remove o `arcdockwin.exe` (projeto à parte em Rust, licença MIT em `dock/LICENSE-ArcDockWin.txt`) e muda as opções dele. Tela: [[Dock]]. Métodos da Api: `dock_state`, `dock_install`, `dock_power(on)`, `dock_set(changes)`, `dock_update`, `dock_remove` ([[webapi.py]]).

- **Pacote**: pasta `dock/` na raiz (`arcdockwin.exe`, `LICENSE-ArcDockWin.txt`, `config/*.txt` com as opções padrão). O build leva tudo com `--add-data "dock;dock"` ([[Build e release]]); `available()` olha `_MEIPASS/dock/`. O `selftest` confere `res["dock"]`.
- **Onde fica**: programa em `%LOCALAPPDATA%\Programs\ArcDockWin`, opções em `%APPDATA%\ArcDockWin` (`settings.txt`, `animation.txt`, `anim_custom.txt`), os mesmos do `Instalar.bat` do pacote original: os dois convivem. Sem administrador.
- **Instalar** (`install`): copia o exe, cria as opções que faltam (nunca pisa nas do usuário), força `auto_update=0` (o "Atualizar" do dock trocaria o programa pelo oficial; aqui quem atualiza é o WebDark) e, numa instalação nova, `autostart=0`. `outdated()` compara o SHA-256 do instalado com o do pacote (cache por tamanho e data: a tela chama a cada 5 s). Só sabe dizer "diferente", não "mais novo".
- **Adotar** (`existing_elsewhere`, `adopt`): acha um `arcdockwin.exe` fora da pasta padrão (processo aberto ou chave Run) e o troca pelo do WebDark sem mexer nas opções (só força `auto_update=0`); se a chave Run apontava para o antigo, passa a apontar para o novo; reabre se estava aberto. Não apaga o exe antigo. `Api.dock_adopt`.
- **Opções** (`OPTIONS`, `read_options`, `apply`): `chave=valor`; `mode "on"` = ligado se a chave não existe (como o dock lê), `"1"` = só liga com 1. O dock guarda tudo na memória e regrava o arquivo inteiro a cada mudança dele, então `apply` só mexe nos arquivos com o dock fechado: fecha, grava, abre de novo. `set_autostart` grava `autostart` e a chave `HKCU\...\Run\ArcDockWin`.
- **Fechar** (`stop`): WM_CLOSE na janela de classe `ArcDockWin` (é o "Sair" do menu dele). O vigia (`--guard <pid>`, mesmo exe) devolve a barra de tarefas do Windows. Matar à força faz o vigia **reabrir** o dock se ele tinha mais de 1 min de vida, então a força é só o último recurso e depois pede-se para fechar de novo o que o vigia reabriu.
- **Abrir** (`start`): `explorer.exe <exe>`, para o dock rodar com o nível normal do usuário mesmo se o WebDark estiver como administrador. `_launch` existe para os testes trocarem.
- `state()` também traz `transparency_off` (`EnableTransparency` = 0) e `win11` (build >= 22000). O pacote `dock/config/settings.txt` vem com os módulos Claude e Codex da barra desligados.
- **Recomendação**: `Api._dock_promo` ([[recs.py]] cuida das outras). Id `dock:arcdock`, dispensa e "nunca" usam `rec_act` como as demais.
- Regras do projeto original: não rodar dois otimizadores de vidro/animação ao mesmo tempo (o dock desliga a animação nativa de minimizar durante a dele).
