---
tags: [backend, instalacao]
arquivo: installer.py
---
# installer.py — instalar como aplicativo do Windows

Por usuário (HKCU), sem admin.

| O quê | Onde |
|---|---|
| Pasta do programa | `INSTALL_DIR` = `%LOCALAPPDATA%\Programs\WebDark`, `EXE` = `…\WebDark.exe` |
| Atalho do menu Iniciar (pesquisa) | `START_LNK` = `%APPDATA%\Microsoft\Windows\Start Menu\Programs\WebDark Otimizador.lnk` |
| Atalho da Área de Trabalho | `_desktop_lnk()` (só na instalação; se o usuário apagar, não volta) |
| "Aplicativos instalados" | `UNINST_KEY` = `HKCU\…\Uninstall\WebDark` (`UninstallString` = `"EXE" --uninstall`) |
| Abrir com o Windows (2026-12-06) | `RUN_KEY` = `HKCU\…\CurrentVersion\Run`, valor `WebDark` = `"EXE" --autostart`. `autostart_on()` lê, `autostart_set(on)` grava/apaga. `install()` sempre liga; `ensure_autostart()` refaz a entrada se sumiu (chamado 20 s após abrir a cópia instalada, em [[webapp.py]]). Desde a 1.4.6 não tem botão para desligar. `uninstall()` apaga. Chave por usuário, sem admin |

## Fluxo ([[webapp.py]] `main`)
- `--uninstall` → `uninstall()`: exige o app fechado (`single.acquire`), apaga atalhos e chave e chama um .bat que apaga a pasta depois que o processo sai. As configurações em `%APPDATA%\FaxinaVarzea` ficam.
- .exe solto (ex.: Downloads, não é o `EXE`, sem `--elevated`) → `offer(prefs)`:
  - já instalado com versão ≥ → abre o instalado e sai;
  - instalado mais velho → pergunta se quer atualizar a instalação;
  - não instalado → pergunta uma vez só (`prefs["install_asked"]`); se aceitar, `install()` copia o .exe, cria atalhos e abre o instalado.
  - instalação quebrada (chave do registro existe mas o .exe sumiu, ex.: antivírus apagou) → `_was_installed()` faz perguntar de novo, mesmo com `install_asked`.
- Cópia instalada aberta → `register_if_needed()` 20 s depois da abertura (`on_start`): só refaz atalho e registro se a versão mudou ou o atalho sumiu (`_registered()`). Antes rodava um PowerShell em toda abertura. Mantém atalho e `DisplayVersion` em dia depois do [[updater.py]].

Atalhos são criados pelo PowerShell (`WScript.Shell`, `_shortcut`). Avisos usam `MessageBoxW` (antes da janela existir).

Testado em 2026-11-02 com pastas falsas: instalar/desinstalar ok. Ver [[Build e release]].
