# -*- mode: python ; coding: utf-8 -*-
# Gera, com o build_webdark.bat, os três resultados do WebDark normal em dist\webdark:
#   WebDark\      o programa em pasta: é assim que ele fica instalado (WebDark.exe + app-<versão>)
#   WebDark.zip   a mesma pasta, que a cópia instalada baixa para se atualizar
#   WebDark.exe   um arquivo só, para baixar: roda solto e instala a pasta
# O instalado não pode ser o arquivo único: ele se descompacta em %TEMP%, onde qualquer programa escreve, e o WebDark
# abre no login como administrador.
import os
import sys
import zipfile

from PyInstaller.utils.hooks import collect_all

sys.path.insert(0, SPECPATH)
import pacote
import version

if version.BETA:
    raise SystemExit('version.py está com BETA = True. Ponha False para gerar o WebDark normal.')

datas = [('web', 'web'), ('icon.png', '.'), ('icon.ico', '.'), ('alternatives.json', '.'), ('dock', 'dock'), ('presentmon', 'presentmon')]
binaries = []
hiddenimports = ['comtypes', 'win32pdh']
for name in ('webview', 'pythonnet', 'clr_loader'):
    d, b, h = collect_all(name)
    datas += d; binaries += b; hiddenimports += h

a = Analysis(['webapp.py'], binaries=binaries, datas=datas, hiddenimports=hiddenimports)
pyz = PYZ(a.pure)
common = dict(name='WebDark', console=False, upx=False, icon=['icon.ico'])

installed = EXE(pyz, a.scripts, [], exclude_binaries=True, contents_directory=pacote.FOLDER, **common)
folder = COLLECT(installed, a.binaries, a.datas, name='WebDark', upx=False)
single = EXE(pyz, a.scripts, a.binaries, a.datas, [(pacote.INNER_EXE, installed.name, 'DATA')], [], **common)

with zipfile.ZipFile(os.path.join(DISTPATH, pacote.ZIP), 'w', zipfile.ZIP_DEFLATED) as z:
    for base, _, files in os.walk(folder.name):
        for f in files:
            path = os.path.join(base, f)
            z.write(path, os.path.relpath(path, folder.name))
