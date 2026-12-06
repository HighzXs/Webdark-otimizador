"""Última leitura pesada guardada em disco (%APPDATA%\\FaxinaVarzea\\cache.json).

Serve para a abertura do app mostrar algo na hora (nota do PC, ficha técnica) enquanto a leitura de verdade roda
em segundo plano. É só cópia: se o arquivo sumir ou estiver estragado, o app lê tudo de novo como antes.
"""
import json
import os
import threading
import time

_lock = threading.Lock()
_mem = None


def _path():
    base = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "FaxinaVarzea")
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "cache.json")


def _load():
    global _mem
    if _mem is None:
        try:
            with open(_path(), encoding="utf-8") as f:
                data = json.load(f)
            _mem = data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            _mem = {}
    return _mem


def get(key, max_age=None):
    """O que foi guardado em `key`, ou None (não tem, ou passou de `max_age` segundos)."""
    with _lock:
        item = _load().get(key)
    if not isinstance(item, dict) or "v" not in item:
        return None
    if max_age is not None and time.time() - float(item.get("t", 0)) > max_age:
        return None
    return item["v"]


def put(key, value):
    with _lock:
        data = _load()
        data[key] = {"t": time.time(), "v": value}
        tmp = _path() + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, _path())
        except (OSError, TypeError, ValueError):
            pass
