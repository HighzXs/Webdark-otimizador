@echo off
rem Gera dist\webdark\WebDark.exe (precisa de: pip install pywebview pystray psutil send2trash pillow pyinstaller)
cd /d %~dp0
python -m PyInstaller --noconfirm --onefile --windowed --name WebDark --icon icon.ico ^
  --add-data "web;web" --add-data "icon.png;." --add-data "icon.ico;." --add-data "alternatives.json;." --add-data "dock;dock" --add-data "presentmon;presentmon" ^
  --collect-all webview --collect-all pythonnet --collect-all clr_loader --hidden-import comtypes --hidden-import win32pdh --distpath dist\webdark webapp.py
echo.
echo Pronto: dist\webdark\WebDark.exe
pause
