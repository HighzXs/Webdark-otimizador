"""Moldura própria da janela (sem a barra de título do Windows).

A janela é criada sem moldura (`frameless`). Este módulo dá o que a moldura do Windows dava:
cantos arredondados no Windows 11, ícone na barra de tarefas, maximizar respeitando a barra de tarefas,
e mover/redimensionar a partir da página (a página manda as coordenadas e aqui a janela é posicionada).
Tudo por ctypes, sem depender de detalhes internos do pywebview.
"""
import ctypes
import os
import sys
from ctypes import wintypes

_u32 = ctypes.WinDLL("user32", use_last_error=True)
_dwm = ctypes.WinDLL("dwmapi")
_shell = ctypes.WinDLL("shell32")

_u32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
_u32.FindWindowW.restype = wintypes.HWND
_u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
_u32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
_u32.MonitorFromWindow.restype = wintypes.HMONITOR
_u32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
_u32.LoadImageW.restype = wintypes.HANDLE
_u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u32.SendMessageW.restype = wintypes.LPARAM
_u32.GetSystemMetrics.argtypes = [ctypes.c_int]
_u32.IsIconic.argtypes = [wintypes.HWND]
_u32.IsWindowVisible.argtypes = [wintypes.HWND]
_dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

SWP_NOZORDER, SWP_NOACTIVATE = 0x0004, 0x0010
DWMWA_WINDOW_CORNER_PREFERENCE = 33                   # Windows 11 (no 10 a chamada só falha, sem efeito)
CORNER_ROUND, CORNER_NONE = 2, 1


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


_u32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MonitorInfo)]


def set_app_id(app_id="WebDark.Otimizador"):
    """Sem isto, rodando pelo python.exe, a barra de tarefas mostra o ícone do Python em vez do nosso."""
    try:
        _shell.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(app_id))
    except Exception:
        pass


class Frame:
    """Uma janela sem moldura. `title` serve para achar o HWND depois que o pywebview cria a janela."""

    def __init__(self, title, min_size=(980, 640)):
        self.title, self.min_w, self.min_h = title, min_size[0], min_size[1]
        self._hwnd = None
        self._normal = None          # posição antes de maximizar (x, y, w, h)

    @property
    def hwnd(self):
        if not self._hwnd:
            self._hwnd = _u32.FindWindowW(None, self.title)
        return self._hwnd

    def in_use(self):
        """A janela está à vista (nem escondida na bandeja nem minimizada)?"""
        h = self.hwnd
        return bool(h and _u32.IsWindowVisible(h) and not _u32.IsIconic(h))

    def rect(self):
        r = wintypes.RECT()
        if not self.hwnd or not _u32.GetWindowRect(self.hwnd, ctypes.byref(r)):
            return None
        return r.left, r.top, r.right - r.left, r.bottom - r.top

    def _work_area(self):
        mi = _MonitorInfo()
        mi.cbSize = ctypes.sizeof(_MonitorInfo)
        mon = _u32.MonitorFromWindow(self.hwnd, 2)                 # MONITOR_DEFAULTTONEAREST
        if not mon or not _u32.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return None
        w = mi.rcWork
        return w.left, w.top, w.right - w.left, w.bottom - w.top

    def _corners(self, pref):
        v = ctypes.c_int(pref)
        try:
            _dwm.DwmSetWindowAttribute(self.hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(v), 4)
        except Exception:
            pass

    def setup(self, icon_path):
        """Chamado quando a janela já existe: cantos arredondados e ícone (pequeno e grande)."""
        if not self.hwnd:
            return False
        self._corners(CORNER_ROUND)
        if icon_path and os.path.exists(icon_path):
            for which, metric in ((0, 49), (1, 11)):               # ICON_SMALL/SM_CXSMICON, ICON_BIG/SM_CXICON
                size = _u32.GetSystemMetrics(metric) or (16 if which == 0 else 32)
                h = _u32.LoadImageW(None, icon_path, 1, size, size, 0x0010)     # IMAGE_ICON, LR_LOADFROMFILE
                if h:
                    _u32.SendMessageW(self.hwnd, 0x0080, which, h)            # WM_SETICON
        return True

    def center(self, w, h):
        """Tamanho exato da janela inteira (o pywebview desconta uma moldura que não existe mais), no meio da área de trabalho."""
        work = self._work_area()
        if not work:
            return False
        wx, wy, ww, wh = work
        w, h = min(int(w), ww), min(int(h), wh)
        return self.place(wx + (ww - w) // 2, wy + (wh - h) // 2, w, h)

    def place(self, x, y, w, h):
        if not self.hwnd:
            return False
        w, h = max(int(w), self.min_w), max(int(h), self.min_h)
        return bool(_u32.SetWindowPos(self.hwnd, None, int(x), int(y), w, h, SWP_NOZORDER | SWP_NOACTIVATE))

    @property
    def maximized(self):
        return self._normal is not None

    def toggle_max(self):
        """Maximizar de verdade numa janela sem moldura cobre a barra de tarefas; aqui ocupa só a área de trabalho."""
        if self._normal is not None:
            x, y, w, h = self._normal
            self._normal = None
            self.place(x, y, w, h)
            self._corners(CORNER_ROUND)
            return False
        cur, work = self.rect(), self._work_area()
        if not cur or not work:
            return False
        self._normal = cur
        self._corners(CORNER_NONE)
        self.place(*work)
        return True

    def forget_max(self):
        """A pessoa arrastou a janela maximizada: ela volta a ser uma janela normal."""
        if self._normal is not None:
            self._normal = None
            self._corners(CORNER_ROUND)


def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)
