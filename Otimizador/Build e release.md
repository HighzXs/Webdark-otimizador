---
tags: [mapa, build]
---
# Build e release

- **Versão**: `version.py` → `VERSION` e `REPO` (`HighzXs/Webdark-otimizador`). A barra lateral mostra `v` + VERSION.
- **Build**: `build_webdark.bat` → PyInstaller onefile → `dist\webdark\WebDark.exe`. Empacota `web/`, `icon.png`, `icon.ico` e `dock/` (o `lumina.exe` do [[Dock]] com versão, licença e opções padrão; `--add-data "dock;dock"`; sem ele a tela Dock avisa que o WebDark veio sem o dock), `presentmon/` (PresentMon da Intel, `--add-data "presentmon;presentmon"`, para [[travadas.py]]), `alternatives.json` (catálogo de alternativas leves, lido por [[recs.py]]; sem ele o app roda, só sem alternativas).
- **Ícone**: `make_icon_webdark.py` desenha o ícone com Pillow e gera `icon.ico` / `icon.png`.
- **Atualização**: [[updater.py]] lê o último GitHub Release, baixa o .exe (só de github.com / githubusercontent.com) e troca o arquivo. Na Api: `update_check`, `update_check_now`, `update_apply` (seção atualização). Banner: `updBanner` / `updStart` em pages5.js. Primeira checagem 60 s após abrir (240 s quando abriu com o Windows), depois a cada 6 h.
- **Atualizar sozinho** (1.4.6, ligado por padrão, desliga em [[Configurações]]): achou versão nova, `_auto_update` baixa numa thread em modo background com `updater.pace` (freia conforme `updater.load()`: CPU/RAM altas = ~130 KB/s) e instala quando a janela está escondida ou minimizada, nenhum jogo detectado, ninguém mexe no PC há 3 min e o PC não está pesado (`_can_install_now`) (`updater.apply(path, "--autostart")`, volta na bandeja). Se a pessoa sair antes, `_shutdown` troca o .exe sem reabrir (`apply(..., restart=False)`). Evento `update:ready`.
- **Autoteste do .exe**: `WebDark.exe --selftest saida.txt` (`selftest` em [[webapp.py]]; confere também `cache` e `memtrim`, campos `trim` e `cache`). `--relaunch-test` testa reabrir.
- **Instalação**: o próprio .exe se instala no menu Iniciar na primeira vez que é aberto solto ([[installer.py]]). Desinstalar por Configurações > Aplicativos.
- **Teste do updater sem GitHub**: servidor HTTP local + `updater.download`/`apply` com `sys.executable` apontando para uma cópia; passou em 2026-11-02 (SHA errado recusado, ACL normal, troca, reabre, .bat some).
- **Lançar**: subir VERSION → buildar → criar Release no GitHub com o .exe anexado.
