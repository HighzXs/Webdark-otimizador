@echo off
rem Gera em dist\webdark: WebDark.exe (para baixar), WebDark.zip (atualizacao) e a pasta WebDark (ver WebDark.spec)
rem Precisa de: pip install pywebview pystray psutil send2trash pillow pyinstaller
cd /d %~dp0
python -m PyInstaller --noconfirm --distpath dist\webdark WebDark.spec
echo.
echo Pronto. No lancamento do GitHub vao os DOIS: dist\webdark\WebDark.exe e dist\webdark\WebDark.zip
pause
