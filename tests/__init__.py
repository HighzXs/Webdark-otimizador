"""Testes do WebDark. Rodar na raiz do projeto: python -m unittest

Nada aqui mexe no PC de verdade: pastas temporárias, registro e comandos do Windows trocados por falsos."""
import atexit
import os
import shutil
import tempfile

# trava: um teste que esquecer de trocar a pasta grava aqui, e não nas configurações de quem está rodando
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="webdark-testes-")
atexit.register(shutil.rmtree, os.environ["APPDATA"], ignore_errors=True)
