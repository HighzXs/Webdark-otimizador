"""Janelas do Windows que o "Otimizar" fecha: pastas do Explorador, Configurações e Gerenciador de Tarefas.

Só pede para a janela fechar (WM_CLOSE): o explorer.exe continua vivo (barra de tarefas) e nada é encerrado à força.
O Gerenciador de Tarefas roda como administrador: sem o WebDark elevado o Windows recusa o pedido.
"""
import ctypes
import time
from ctypes import wintypes

PREFIX = "janela:"
NAMES = {"janela:explorer": "Janelas do Explorador de Arquivos", "janela:config": "Configurações do Windows",
         "janela:tarefas": "Gerenciador de Tarefas"}
_SETTINGS_TITLES = ("Configurações", "Settings")

_u32 = ctypes.WinDLL("user32", use_last_error=True)
_dwm = ctypes.WinDLL("dwmapi")


def kind(cls, title):
    """Qual das três é a janela, ou None."""
    if cls == "CabinetWClass":
        return "janela:explorer"
    if cls == "TaskManagerWindow":
        return "janela:tarefas"
    if cls == "ApplicationFrameWindow" and title in _SETTINGS_TITLES:
        return "janela:config"
    return None


def _find():
    """{chave: [hwnd]} das janelas abertas (minimizadas contam; as escondidas pelo Windows não)."""
    out = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        if not _u32.IsWindowVisible(h):
            return True
        cloaked = wintypes.DWORD()
        _dwm.DwmGetWindowAttribute(wintypes.HWND(h), 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if cloaked.value:
            return True
        cls, title = ctypes.create_unicode_buffer(80), ctypes.create_unicode_buffer(80)
        _u32.GetClassNameW(wintypes.HWND(h), cls, 80)
        _u32.GetWindowTextW(wintypes.HWND(h), title, 80)
        k = kind(cls.value, title.value)
        if k:
            out.setdefault(k, []).append(h)
        return True

    _u32.EnumWindows(each, 0)
    return out


def rows():
    """No formato de usage.closable_now."""
    return [{"exe": k, "count": len(v), "ram_mb": 0.0, "cpu": 0.0, "gpu": 0.0} for k, v in _find().items()]


def close(key, wait=2.0):
    """True se todas as janelas daquele tipo sumiram."""
    hwnds = _find().get(key)
    if not hwnds:
        return False
    for h in hwnds:
        _u32.PostMessageW(wintypes.HWND(h), 0x0010, 0, 0)            # WM_CLOSE
    end = time.time() + wait
    while time.time() < end:
        if key not in _find():
            return True
        time.sleep(0.2)
    return False
