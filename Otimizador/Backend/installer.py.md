---
tags: [backend, instalacao]
arquivo: installer.py
---
# installer.py — instalar como aplicativo do Windows

Para todos os usuários, em Arquivos de Programas, com administrador. O WebDark abre no login já como administrador, então o .exe **precisa** ficar onde só administrador escreve: numa pasta do usuário, qualquer programa trocaria o .exe e ganharia administrador. As pastas vêm do registro da máquina, nunca de variável de ambiente.

| O quê | Onde |
|---|---|
| Pasta do programa | `INSTALL_DIR` = `C:\Program Files\WebDark`: `EXE` = `…\WebDark.exe` (pequeno) e `…\app-<versão>\` com o resto ([[pacote.py]]) |
| Atalho do menu Iniciar (pesquisa) | `START_LNK` (menu comum, `C:\ProgramData\…`) |
| Atalho da Área de Trabalho | `DESKTOP_LNK` (pública; só na primeira instalação: se a pessoa apagar, não volta) |
| "Aplicativos instalados" | `UNINST_KEY` em `HKLM` (`UninstallString` = `"EXE" --uninstall`) |
| Abrir com o Windows | tarefa agendada `TASK` = `WebDark`, no login de quem usa a tela (`_session_user`), maior privilégio, `"EXE" --autostart`. Vai por XML (`_task_xml`) porque o padrão do `schtasks` não abre na bateria, fecha depois de 3 dias e roda com prioridade baixa. `autostart_on` / `autostart_set` / `ensure_autostart` (refaz se sumiu; se a pessoa desligou no Agendador, respeita). `start_by_task(exe)` abre por ela sem aviso do Windows ([[betaswap.py]]) |
| Jeito antigo (até a 1.4.9) | `OLD_DIR` = `%LOCALAPPDATA%\Programs\WebDark`, `OLD_EXE`, chave `Run` e registro em `HKCU` |

## Fluxo (quem decide é `abertura.prepare`, ver [[webapp.py]])
- .exe solto (ex.: Downloads) → `offer(prefs)`: já instalado com versão igual ou mais nova → abre o instalado; mais velho → pergunta se quer atualizar; não instalado → pergunta uma vez só (`install_asked`; instalação quebrada pergunta de novo). Aceitou → reabre com `--install` pedindo administrador → `install_elevated()` fecha o que estiver aberto, instala e abre.
- **Mudança de pasta** (`migrate`): a cópia antiga aberta como administrador se instala no lugar novo, conserta atalhos fixados (`_repoint`), tira chave `Run`, registro e atalho antigos e abre a nova, sem perguntar. Quem tinha desligado o início no Gerenciador de Tarefas continua desligado. No login a cópia antiga abre como antes, sem aviso. Falhou → continua no lugar antigo. O .exe antigo ainda aberto sai depois (`clean_old_dir`, 20 s após abrir a nova).
- `--uninstall` → `uninstall()`: pede administrador, pergunta, fecha o app, apaga atalhos, tarefa e registro; a pasta sai por um comando direto (`_rmdir_later`), sem .bat em pasta temporária. As configurações em `%APPDATA%\FaxinaVarzea` ficam.

Conta comum (administrador é outra pessoa): a tarefa é da conta comum e abre sem administrador; a cópia antiga não muda de pasta sozinha.

O .exe que se baixa é um arquivo só e se descompacta em `%TEMP%`, onde qualquer programa escreve. Por isso o instalado é outra coisa: roda em pasta, direto de Arquivos de Programas. A instalação em si ainda sai do .exe único: vale confiar no arquivo que a pessoa baixou.

Testes: `tests/test_installer.py`, com registro e agendador falsos (`tests/fakes.py`). Instalar de verdade, com o aviso do Windows, só à mão.
