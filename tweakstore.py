"""Valores anteriores dos ajustes de sistema (powercfg, BCD, MSI de GPU...), para o "desfazer" voltar ao que o PC tinha.

Fica em %APPDATA%\\FaxinaVarzea\\tweak_prev.json. O tipo de início dos serviços usa o services.json do svcopt.py
(assim o "desfazer tudo" dos serviços também enxerga o que os ajustes novos mudaram)."""
import json
import os


def _file():
    base = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "FaxinaVarzea")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "tweak_prev.json")


def _load():
    try:
        with open(_file(), encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(d):
    try:
        with open(_file(), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except OSError:
        pass


def get(key, default=None):
    return _load().get(key, default)


def put_once(key, value):
    """Guarda só se ainda não houver nada guardado para o ajuste (o valor original vale mais que um posterior)."""
    d = _load()
    if key not in d:
        d[key] = value
        _save(d)


def drop(key):
    d = _load()
    if d.pop(key, None) is not None:
        _save(d)
