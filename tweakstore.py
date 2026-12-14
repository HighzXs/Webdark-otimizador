"""Valores anteriores dos ajustes de sistema (powercfg, BCD, MSI de GPU...), para o "desfazer" voltar ao que o PC tinha.

Fica em %APPDATA%\\FaxinaVarzea\\tweak_prev.json. O tipo de início dos serviços usa o services.json do svcopt.py
(assim o "desfazer tudo" dos serviços também enxerga o que os ajustes novos mudaram)."""
import contextlib
import json
import os
import threading
import winreg

_HIVES = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}
_rec = threading.local()                  # qual ajuste está sendo aplicado nesta thread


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


def set_value(key, value):
    d = _load()
    d[key] = value
    _save(d)


def drop(key):
    d = _load()
    if d.pop(key, None) is not None:
        _save(d)


# ------------------------------------------------------------ valor anterior do registro
@contextlib.contextmanager
def recording(key):
    """Enquanto um ajuste é APLICADO: cada remember() guarda o que havia antes, para o desfazer voltar a isso."""
    _rec.key = key
    try:
        yield
    finally:
        _rec.key = None


def _pack(value):
    return {"hex": value.hex()} if isinstance(value, bytes) else value


def remember(hive, path, name, value, view=0):
    """Chamado antes de gravar `value` (None = vai apagar). Fora de um recording() não faz nada.
    Não guarda quem já está no valor do ajuste (aplicado antes desta versão): aí o desfazer usa o padrão de sempre."""
    key = getattr(_rec, "key", None)
    if not key:
        return
    root = "HKLM" if hive == winreg.HKEY_LOCAL_MACHINE else "HKCU"
    ident = f"{root}|{path}|{name}"
    saved = get(key) or {}
    if ident in saved:                    # o primeiro valor é o original
        return
    try:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view) as k:
            data, typ = winreg.QueryValueEx(k, name)
        old = [typ, _pack(data)]
    except FileNotFoundError:
        old = None                        # não existia: desfazer = apagar
    except OSError:
        return                            # não deu para ler: melhor não inventar
    if (old is None and value is None) or (old is not None and old[1] == _pack(value)):
        return
    saved[ident] = old
    set_value(key, saved)


def restore(key, view=0):
    """Volta cada valor guardado do ajuste e esquece o registro. True se havia algo para voltar."""
    saved = get(key)
    if not saved:
        return False
    for ident, old in saved.items():
        root, path, name = ident.split("|", 2)
        hive = _HIVES[root]
        if old is None:
            try:
                with winreg.OpenKey(hive, path, 0, winreg.KEY_SET_VALUE | view) as k:
                    winreg.DeleteValue(k, name)
            except FileNotFoundError:
                pass
        else:
            typ, data = old
            if isinstance(data, dict):
                data = bytes.fromhex(data["hex"])
            with winreg.CreateKeyEx(hive, path, 0, winreg.KEY_SET_VALUE | view) as k:
                winreg.SetValueEx(k, name, 0, typ, data)
    drop(key)
    return True
