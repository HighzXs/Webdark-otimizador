"""Pasta dos dados do WebDark. A versão beta usa uma pasta própria, para as escolhas e históricos dela não se misturarem.

O que serve para desfazer mudanças no Windows não pode se dividir: os valores antigos ficam em shared_dir(), e o que uma
edição deixou no meio (Modo game, congelados) a outra desfaz ao abrir (betaswap.records)."""
import os
import shutil

import version

NORMAL = "FaxinaVarzea"
BETA = NORMAL + "-beta"
FOLDER = BETA if version.BETA else NORMAL
# na primeira abertura a beta copia só o que é escolha sua; registros de coisas em andamento ficam de fora
_COPY = ("preferences.json", "settings.json", "usage.json")


def appdata():
    return os.environ.get("APPDATA") or os.path.expanduser("~")


def shared_dir():
    """Pasta comum às duas edições: os valores antigos dos ajustes e serviços."""
    base = os.path.join(appdata(), NORMAL)
    os.makedirs(base, exist_ok=True)
    return base


def data_dir():
    base = os.path.join(appdata(), FOLDER)
    if version.BETA and not os.path.isdir(base):
        os.makedirs(base, exist_ok=True)
        for name in _COPY:
            try:
                shutil.copy2(os.path.join(appdata(), NORMAL, name), os.path.join(base, name))
            except OSError:
                pass
    os.makedirs(base, exist_ok=True)
    return base
