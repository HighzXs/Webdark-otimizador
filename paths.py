"""Pasta dos dados do WebDark. A versão beta usa uma pasta própria: ela grava registros (apps fechados, serviços
parados) que o WebDark normal não conhece e poderia apagar ao regravar o mesmo arquivo."""
import os
import shutil

import version

NORMAL = "FaxinaVarzea"
FOLDER = NORMAL + "-beta" if version.BETA else NORMAL
# na primeira abertura a beta copia só o que é escolha sua; registros de coisas em andamento ficam de fora
_COPY = ("preferences.json", "settings.json", "usage.json")


def appdata():
    return os.environ.get("APPDATA") or os.path.expanduser("~")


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
