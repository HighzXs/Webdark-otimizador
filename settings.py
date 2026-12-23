"""Configurações do usuário (guardadas em %APPDATA%\\FaxinaVarzea\\settings.json)."""
import paths
import os

import jsonfile

DEFAULTS = {"background": False, "scan_minutes": 60, "last_notice": 0.0, "tray_tip_shown": False}


def _path():
    base = paths.data_dir()
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "preferences.json")   # settings.json é do vigia de temperatura (thermal.py)


_store = jsonfile.JsonFile(_path)


def load():
    return {**DEFAULTS, **_store.load()}


def save(data):
    try:
        _store.save(data)
    except OSError:
        pass
