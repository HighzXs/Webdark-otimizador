---
tags: [backend, entrada]
arquivo: webapp.py
---
# webapp.py — ponto de entrada

- `main()`: trata `--selftest` / `--relaunch-test` / `--uninstall`, `--install`; chama `abertura.prepare` (tabela abaixo) e, se for a vez deste processo, cria a janela pywebview **sem moldura** (`frameless=True`, `easy_drag=False`, `shadow=True`; 1489×812, mín. 980×640 em pixels lógicos, encolhidos por `winframe.fit_size` em tela pequena) com `js_api=Api()` e um [[winframe.py]] `Frame`, passado em `api.attach(window, frame)`. `--netmon` roda o medidor de rede por app (netmon.py) e sai. **`--autostart`** (o Windows abre assim no login, ver [[installer.py]]): a janela nasce `hidden=True`, `on_start` liga a bandeja (`_tray_start`) e, se a bandeja falhar, mostra a janela (senão não haveria como abrir). Abrir o app de novo traz a janela escondida (`single.listen`); se já há instância e veio `--autostart`, sai quieto sem trazer janela. No JS as leituras da abertura esperam a janela aparecer (`later` em [[core.js]]). Procurar atualização: 60 s após abrir (240 s com `--autostart`).
- `winframe.set_app_id()` antes da janela: a barra de tarefas mostra o ícone do WebDark mesmo rodando pelo python.exe.
- `on_start()`: espera a janela aparecer, `frame.setup(icon.ico)` (cantos arredondados no Windows 11 e ícone), `frame.center(*size)` (tamanho lógico vezes a escala da tela, no meio; o pywebview desconta uma moldura que não existe). `frame.bind(window)` antes e `events.restored += frame.refresh`, bandeja se o segundo plano estiver ligado, `api.shrink_self` após 25 s, checagem de atualização após 8 s. A janelinha da temperatura não é mais criada aqui (ver `webapi._overlay_create`).
- `resource(nome)`: caminho de arquivo empacotado (`sys._MEIPASS` no .exe).
- `python webapp.py second` abre na segunda tela (testes).

## Instância única e quem fica aberto (abertura.py, single.py)
| Situação | O que acontece |
|---|---|
| Ícone, com o app já como administrador | `single.ask_show()`: a janela aparece, sem aviso do Windows |
| Ícone, com o app escondido sem administrador | aviso do Windows; o novo pede a vez (`single.take`), o antigo fecha direito e o novo assume |
| Ícone, recusou o aviso | mostra o que já está aberto; se não há nada, abre sem administrador |
| Login pela tarefa agendada | sobe escondido, já como administrador |
| Cópia da pasta antiga como administrador | `installer.migrate` |

`single.announce(admin)` cria dois eventos do Windows ("apareça" e "feche") e `single.listen(show, leave)` atende. "Apareça" aceita pedido de quem não é administrador; "feche" de um app administrador só aceita de administrador. Benchmark rodando não cede a vez. Testes em `tests/test_abertura.py` (dois processos de verdade).

- **Reabrir como administrador** (`Api.relaunch_admin`): usa `Api.quit` (não `window.destroy`). Motivo: no modo segundo plano `_on_closing` só esconde a janela, o processo antigo ficava vivo segurando o mutex e o processo elevado desistia após 12 s (bug corrigido em 2026-11-02).
- Versões até a 1.4.9 não atendem os pedidos: aí vale `single.focus_existing(TITLE)`.
- Testado no .exe buildado: selftest ok; janela escondida volta ao abrir o .exe de novo; sobra uma única instância. O fluxo com UAC não é automatizável, testar à mão.

Ver [[Build e release]], [[webapi.py]], [[Utilitários]].
