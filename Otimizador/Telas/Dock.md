---
tags: [tela]
arquivos: [web/pagesdock.js, dock.py, dock/]
---
# Dock (beta)
Menu: Sistema / Dock (`Pages.dock`, tela inteira, sem abas; `current === "dock"`). O ArcDockWin é uma dock e uma barra do topo no estilo do macOS para o Windows 11, escrito em Rust (MIT). O WebDark leva o `arcdockwin.exe` dentro do próprio .exe e cuida dele; quem faz o trabalho é [[dock.py]] (`Api.dock_*`). Nada liga sozinho. Não confundir com o menu lateral do WebDark, que no código também se chama dock (`#dock`, `dockSetup` em [[core.js]]).

- **Estado `#dk-body`**: `dock_state()` ao abrir e a cada 4 s com a tela aberta (o dock pode ser fechado por ele mesmo, no "Sair" do menu dele). Toda ação (`run()`) devolve `{ok, msg, state}` e a tela redesenha com o `state`.
- **Cartão do status**: selo Beta, "Não instalada / Ligada / Desligada", botões **Instalar e ligar** (pede confirmação), **Ligar** / **Desligar** (`dock_power`), **Atualizar a dock** (só se `outdated`: o do WebDark é diferente do instalado; `dock_update`). Antes de instalar mostra o aviso de que a dock ocupa o lugar da barra de tarefas.
- **Ajustes** (só instalado): interruptores `.sw[data-k]` em cima de `dock.OPTIONS` mais "Abrir com o Windows" (`autostart`), e o seletor do efeito de minimizar (`#dk-effect`, desligado se a animação está desligada). Cada mudança chama `dock_set({chave: bool})`, que fecha o dock, grava e abre de novo (ele guarda as opções na memória e só lê ao abrir).
- **Remover**: `dock_remove` (confirmação). Fecha, tira da inicialização e apaga o programa; as opções e os apps fixados ficam em `%APPDATA%\ArcDockWin`.
- **Recomendação**: enquanto o dock não está instalado, o cartão de [[Recomendações]] no Início mostra "Dock e barra do topo estilo macOS" (Beta) com Conhecer (vai para esta tela), Dispensar (14 dias) e Nunca sugerir. Aparece mesmo com a observação desligada.
- Sem eventos Python → JS. Dicas em `TIPS.dock` (`web/pageshelp.js`).
