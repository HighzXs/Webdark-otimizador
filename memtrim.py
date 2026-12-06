"""Devolve ao Windows a RAM que o próprio WebDark não está usando.

O app (Python + .NET) e o WebView2 dele ficam com muita memória "de reserva" depois de abrir: lixo da inicialização,
páginas que já foram desenhadas, caches. `EmptyWorkingSet` tira isso do conjunto de trabalho; o que for preciso
de novo volta sozinho (o Windows lê de volta da memória em cache, sem disco, em microssegundos).
Só mexe no próprio processo e nos filhos dele (o WebView2). Não fecha nada e não perde dado.
"""
import ctypes
import os

import psutil

_PROCESS_SET_QUOTA, _PROCESS_QUERY_INFORMATION = 0x0100, 0x0400
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_psapi = ctypes.WinDLL("psapi", use_last_error=True)
_k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
_k32.OpenProcess.restype = ctypes.c_void_p
_k32.CloseHandle.argtypes = [ctypes.c_void_p]
_psapi.EmptyWorkingSet.argtypes = [ctypes.c_void_p]


def _working_set(pid):
    try:
        return psutil.Process(pid).memory_info().rss
    except (psutil.Error, OSError):
        return 0


def shrink():
    """Tira da RAM o que o WebDark e o WebView2 dele não estão usando. -> (bytes liberados, processos mexidos)."""
    me = psutil.Process(os.getpid())
    try:
        pids = [me.pid] + [c.pid for c in me.children(recursive=True)]
    except psutil.Error:
        pids = [me.pid]
    freed, touched = 0, 0
    for pid in pids:
        before = _working_set(pid)
        h = _k32.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_QUERY_INFORMATION, 0, pid)
        if not h:
            continue                                   # processo protegido ou que acabou de sair: pula
        try:
            if _psapi.EmptyWorkingSet(h):
                touched += 1
                freed += max(0, before - _working_set(pid))
        finally:
            _k32.CloseHandle(h)
    return freed, touched
