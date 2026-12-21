---
tags: [tela]
arquivos: [web/pagesdock.js, dock.py, dock/]
---
# Dock (beta)
Menu: Sistema / Dock (`Pages.dock`, tela inteira, sem abas; `current === "dock"`). A Lumina (fork do ArcDockWin) é uma dock e uma barra do topo no estilo do macOS para o Windows 11, escrito em Rust (MIT). O WebDark leva o `lumina.exe` dentro do próprio .exe, atualiza sozinho e cuida dela; quem faz o trabalho é [[dock.py]] (`Api.dock_*`). Nada liga sozinho. Não confundir com o menu lateral do WebDark, que no código também se chama dock (`#dock`, `dockSetup` em [[core.js]]).

- **Estado `#dk-body`**: `dock_state()` ao abrir e a cada 5 s com a tela aberta (o dock pode ser fechado por ele mesmo, no "Sair" do menu dele). Toda ação (`run()`) devolve `{ok, msg, state}` e a tela redesenha com o `state`.
- **Cartão do status**: selo Beta, "Não instalada / Ligada / Desligada", botões **Instalar e ligar** (pede confirmação), **Ligar** / **Desligar** (`dock_power`), **Trocar pela do WebDark** (só se `outdated`: versão menor que a do pacote; normalmente `maintain` já atualizou; `dock_update`). Antes de instalar mostra o aviso de que a dock ocupa o lugar da barra de tarefas.
- **Quem já usava o dock** (`state().foreign` = caminho de uma dock (Lumina ou ArcDockWin) fora da pasta padrão, achado no processo aberto ou na chave Run): selo "Já instalada, fora do WebDark" e botão **Usar a do WebDark** (`dock_adopt`, com confirmação). Fecha o dock, copia o do WebDark para a pasta padrão, mantém as opções e os apps fixados (moram em `%APPDATA%`), aponta o abrir com o Windows para o novo e reabre. O exe antigo não é apagado. O ArcDockWin na pasta padrão migra sozinho (`dock.migrate`).
- **Avisos no cartão**: `win11` falso (build < 22000) → "feita para o Windows 11"; `transparency_off` (ajuste `transp` de Sistema ou o Windows) → o vidro fica sem desfoque, com botão que leva a Sistema.
- **Ajustes** (só instalado): interruptores `.sw[data-k]` em cima de `dock.OPTIONS` mais "Abrir com o Windows" (`autostart`), e o seletor do efeito de minimizar (`#dk-effect`, desligado se a animação está desligada). Cada mudança chama `dock_set({chave: bool})`, que fecha o dock, grava e abre de novo (ele guarda as opções na memória e só lê ao abrir).
- **Remover**: `dock_remove` (confirmação). Fecha, tira da inicialização e apaga o programa; as opções e os apps fixados ficam em `%APPDATA%\Lumina`.
- **Recomendação**: `home_state().dock` (mesma dica de `rec_state().dock`) traz `mode`: `new` (não tem dock) ou `adopt` (já usa um, fora da pasta padrão ou diferente do do WebDark; texto "Você já usa a dock: deixe o WebDark cuidar dela"). A fila do [[Início]] mostra "Dock e barra do topo estilo macOS" (Beta) com Conhecer (vai para esta tela), Agora não (14 dias) e Nunca sugerir. Aparece mesmo com a observação desligada.
- A dica só aparece no Windows 11. `lumina.exe` e `arcdockwin.exe` estão em `system.PROTECTED_NAMES`: Processos, Memória e as recomendações não fecham nem sugerem fechar (à força o vigia reabre).
- Sem eventos Python → JS. Dicas em `TIPS.dock` (`web/pageshelp.js`).
