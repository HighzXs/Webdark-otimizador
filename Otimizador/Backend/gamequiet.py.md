---
tags: [backend]
arquivo: gamequiet.py
---
# gamequiet.py: o que sai do caminho durante o jogo

Perfis Normal e Agressivo do [[gamemode.py]].

- `SERVICES`: `updates` (wuauserv, bits, DoSvc), `indexer` (WSearch, SysMain), `spooler` (só com a fila vazia). Só para e liga (pywin32), nunca muda o tipo de início. Precisa de administrador; pula serviço com dependentes ligados.
- `APPS`: `sync` (OneDrive, Dropbox), `chat` (Teams, WhatsApp, Telegram, Skype, Zoom), `phone` (Vincular ao Celular, Widgets; não reabrem). WM_CLOSE; o que ficar na bandeja é encerrado; OneDrive sai com `/shutdown`.
- `SUSPEND`: atualizadores (Google, Edge, Adobe, Java) só pausados.
- `pick_close` (puro): não fecha app que tem janela na tela, som ou microfone em qualquer processo filho; sem leitura de som não fecha conversa.
- `Quiet`: grava antes de mexer (`record`/`load`), `restore()` (serviços e pausas), `close_apps`, `pending`/`reopen`/`forget` (`pending` tira da lista o que já está aberto).
- Os fechados pelo "otimizar ao abrir o jogo" (`auto`) voltam sem perguntar: no fim do jogo, ao fechar o WebDark e na próxima abertura (`GameMode._reopen_unasked`). Com o jogo aberto ficam no registro.
- `launch_user`: reabre sem administrador mesmo com o WebDark elevado (token do Explorer); app da Store abre por `shell:AppsFolder`; se o token falhar, abre pelo `explorer.exe`.
