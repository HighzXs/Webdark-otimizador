"""Garante que só exista um WebDark aberto, e deixa um processo falar com o outro: "apareça" e "me dá a vez"."""
import ctypes
import threading
import time
from ctypes import wintypes

import version

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
_k32.CreateMutexW.restype = ctypes.c_void_p
_k32.CloseHandle.argtypes = [ctypes.c_void_p]
_k32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p]
_k32.CreateEventW.restype = ctypes.c_void_p
_k32.OpenEventW.argtypes = [wintypes.DWORD, ctypes.c_int, ctypes.c_wchar_p]
_k32.OpenEventW.restype = ctypes.c_void_p
_k32.SetEvent.argtypes = [ctypes.c_void_p]
_k32.WaitForMultipleObjects.argtypes = [wintypes.DWORD, ctypes.c_void_p, ctypes.c_int, wintypes.DWORD]
_k32.LocalFree.argtypes = [ctypes.c_void_p]
_adv = ctypes.WinDLL("advapi32", use_last_error=True)
_adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [ctypes.c_wchar_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]

_BASE, _BETA = "Local\\FaxinaVarzea", ".Beta" if version.BETA else ""
_ALREADY_EXISTS = 183
_SIGNAL = 0x0002                   # EVENT_MODIFY_STATE
# "Apareça" qualquer programa da pessoa pode pedir, mesmo sem administrador (é o clique no ícone). "Feche" só quem tem
# a mesma permissão ou mais.
_FULL = "(A;;GA;;;SY)(A;;GA;;;BA)"
_ANYONE = "D:" + _FULL + "(A;;0x100002;;;IU)S:(ML;;NW;;;ME)"
_ADMINS = "D:" + _FULL
_handle = None
_events = None                     # (apareça, feche), de quem está com a vez


def _name(kind):
    return f"{_BASE}.{kind}{_BETA}"


def acquire(wait=0.0):
    """True se esta é a única instância. `wait` dá tempo da instância anterior terminar (ex.: reabrir como admin)."""
    global _handle
    if _handle:
        return True
    deadline = time.time() + wait
    while True:
        h = _k32.CreateMutexW(None, 0, _name("SingleInstance"))
        if h and ctypes.get_last_error() != _ALREADY_EXISTS:
            _handle = h
            return True
        if h:
            _k32.CloseHandle(h)
        if time.time() >= deadline:
            return False
        time.sleep(0.3)


def release():
    """Solta a vez (o Windows solta sozinho quando o processo termina)."""
    global _handle, _events
    for h in (_handle, *(_events or ())):
        if h:
            _k32.CloseHandle(h)
    _handle = _events = None


def _create_event(kind, sddl):
    class _SA(ctypes.Structure):
        _fields_ = [("n", wintypes.DWORD), ("sd", ctypes.c_void_p), ("inherit", ctypes.c_int)]
    sd = ctypes.c_void_p()
    if not _adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(sd), None):
        return None
    try:
        sa = _SA(ctypes.sizeof(_SA), sd, 0)
        return _k32.CreateEventW(ctypes.byref(sa), 0, 0, _name(kind))      # volta sozinho depois de atendido
    finally:
        _k32.LocalFree(sd)


def announce(admin):
    """Quem ficou com a vez diz que atende pedidos, e se é administrador (muda o nome do pedido de aparecer)."""
    global _events
    _events = (_create_event("ShowAdmin" if admin else "Show", _ANYONE), _create_event("Leave", _ADMINS if admin else _ANYONE))


def listen(show, leave):
    """Atende os pedidos numa thread. O que chegou entre announce() e listen() não se perde."""
    if not _events or not all(_events):
        return

    def loop():
        handles = (ctypes.c_void_p * 2)(*_events)
        while True:
            i = _k32.WaitForMultipleObjects(2, handles, 0, 0xFFFFFFFF)
            if i not in (0, 1):
                return
            try:
                (show, leave)[i]()
            except Exception:
                pass
    threading.Thread(target=loop, daemon=True, name="instancia").start()


def _open(kind):
    return _k32.OpenEventW(_SIGNAL, 0, _name(kind))


def _signal(kind):
    h = _open(kind)
    if not h:
        return False
    try:
        return bool(_k32.SetEvent(h))
    finally:
        _k32.CloseHandle(h)


def admin_running():
    """Há um WebDark aberto como administrador?"""
    h = _open("ShowAdmin")
    if h:
        _k32.CloseHandle(h)
    return bool(h)


def ask_show():
    """Pede para o que está aberto aparecer. Funciona sem administrador, mesmo que ele tenha. -> False se ninguém atende
    (nada aberto, ou versão antiga: aí use focus_existing)."""
    ctypes.windll.user32.AllowSetForegroundWindow(0xFFFFFFFF)      # deixa o outro processo vir para a frente
    return _signal("ShowAdmin") or _signal("Show")


def take(wait):
    """Fica com a vez: pede para o que está aberto fechar direito e espera até `wait` segundos. -> True se conseguiu."""
    deadline = time.time() + wait
    while not acquire():
        _signal("Leave")
        if time.time() >= deadline:
            return False
        time.sleep(0.3)
    return True


def focus_existing(title):
    """Traz a janela que já está aberta (mesmo escondida na bandeja) para a frente."""
    u = ctypes.windll.user32
    hwnd = u.FindWindowW(None, title)
    if not hwnd:
        return False
    u.ShowWindow(hwnd, 5)          # SW_SHOW (tira da bandeja)
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)      # SW_RESTORE (tira da barra de tarefas)
    u.keybd_event(0x12, 0, 0, 0)   # um Alt "aperta e solta" libera o SetForegroundWindow para quem acabou de ser aberto
    u.keybd_event(0x12, 0, 2, 0)
    u.BringWindowToTop(hwnd)
    u.SetForegroundWindow(hwnd)
    return True
