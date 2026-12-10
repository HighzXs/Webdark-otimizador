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
_u32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
_u32.FindWindowExW.restype = wintypes.HWND
_u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_u32.IsWindow.argtypes = [wintypes.HWND]
_u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_u32.GetWindowLongW.restype = wintypes.LONG
_u32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
_u32.SetWindowLongW.restype = wintypes.LONG
_u32.GetDpiForWindow.argtypes = [wintypes.HWND]
_u32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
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

SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER, SWP_NOACTIVATE, SWP_FRAMECHANGED = 0x0001, 0x0002, 0x0004, 0x0010, 0x0020
GWL_EXSTYLE, WS_EX_LAYERED = -20, 0x00080000
DWMWA_WINDOW_CORNER_PREFERENCE = 33                   # Windows 11 (no 10 a chamada só falha, sem efeito)
CORNER_ROUND, CORNER_NONE = 2, 1


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


_u32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MonitorInfo)]


def _dpi(hwnd=None):
    """DPI da janela (ou do sistema, sem janela). 96 = 100%. Windows antigo sem as funções: 96."""
    try:
        d = _u32.GetDpiForWindow(hwnd) if hwnd else _u32.GetDpiForSystem()
        return int(d) or 96
    except Exception:
        return 96


def fit_size(size, min_size):
    """Tamanho e mínimo da janela (em pixels lógicos, como o pywebview recebe) que cabem na área de trabalho da tela principal.

    Notebook 1366x768 com escala de 125% tem uns 1093x582 lógicos de área útil: o mínimo de 980x640 deixava a janela maior
    que a tela, com o pé atrás da barra de tarefas, e o "maximizar" não cabia. Chamar antes de criar a janela.
    """
    try:
        _u32.SetProcessDPIAware()                  # o pywebview faz o mesmo ao abrir; aqui vem antes para ler a tela em pixels reais
        r = wintypes.RECT()
        if not _u32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):     # SPI_GETWORKAREA
            return tuple(size), tuple(min_size)
        s = _dpi() / 96
        ww, wh = int((r.right - r.left) / s), int((r.bottom - r.top) / s)
    except Exception:
        return tuple(size), tuple(min_size)
    mw, mh = min(min_size[0], ww), min(min_size[1], wh)
    return (max(mw, min(size[0], ww)), max(mh, min(size[1], wh))), (mw, mh)


def _own_window(title):
    """Janela de nível de cima deste processo com esse título (outra instância do WebDark pode estar fechando com o mesmo)."""
    me, h = os.getpid(), None
    while True:
        h = _u32.FindWindowExW(None, h, None, title)
        if not h:
            return None
        pid = wintypes.DWORD()
        _u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value == me:
            return h


def set_app_id(app_id="WebDark.Otimizador"):
    """Sem isto, rodando pelo python.exe, a barra de tarefas mostra o ícone do Python em vez do nosso."""
    try:
        _shell.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(app_id))
    except Exception:
        pass


class Frame:
    """Uma janela sem moldura. `title` serve para achar o HWND depois que o pywebview cria a janela."""

    def __init__(self, title, min_size=(980, 640)):
        self.title, self.min_w, self.min_h = title, min_size[0], min_size[1]     # mínimo em pixels lógicos (100%)
        self._hwnd = None
        self._window = None          # a janela do pywebview (bind): dá o HWND certo sem procurar pelo título
        self._normal = None          # posição antes de maximizar (x, y, w, h)
        self._icon = None

    def bind(self, window):
        self._window = window

    @property
    def hwnd(self):
        """HWND da janela. Antes era FindWindow pelo título e ficava guardado para sempre: ao reabrir como administrador ou
        depois de atualizar, o processo velho (mesmo título) ainda estava fechando e os cantos, o ícone, o tamanho e o
        mover/redimensionar iam para a janela errada; a nova ficava quadrada e as bordas não respondiam."""
        if self._hwnd and _u32.IsWindow(self._hwnd):
            return self._hwnd
        self._hwnd = self._native_hwnd() or _own_window(self.title)
        return self._hwnd

    def _native(self):
        return getattr(self._window, "native", None) if self._window is not None else None

    def _native_hwnd(self):
        n = self._native()
        try:
            return int(n.Handle.ToInt64()) if n is not None else None
        except Exception:
            return None

    @property
    def scale(self):
        return _dpi(self.hwnd) / 96

    def _min(self):
        """Mínimo em pixels reais: escala da tela, sem passar da área de trabalho."""
        s, work = self.scale, self._work_area()
        mw, mh = int(self.min_w * s), int(self.min_h * s)
        if work:
            mw, mh = min(mw, work[2]), min(mh, work[3])
        return mw, mh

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
        self._icon = icon_path
        return self.refresh()

    def refresh(self):
        """Refaz o visual da moldura. Seguro chamar a qualquer hora (ao mostrar pela bandeja, ao voltar de minimizado).

        A janela que nasce escondida (abrir com o Windows) passa por Opacity 0 no pywebview, o que a torna uma janela
        "layered"; o Windows 11 não arredonda janela layered e o WebView2 desenha pior nela. Aqui ela deixa de ser.
        """
        h = self.hwnd
        if not h:
            return False
        self._unlayer(h)
        self._corners(CORNER_NONE if self.maximized else CORNER_ROUND)
        if self._icon and os.path.exists(self._icon):
            for which, metric in ((0, 49), (1, 11)):               # ICON_SMALL/SM_CXSMICON, ICON_BIG/SM_CXICON
                size = _u32.GetSystemMetrics(metric) or (16 if which == 0 else 32)
                ico = _u32.LoadImageW(None, self._icon, 1, size, size, 0x0010)     # IMAGE_ICON, LR_LOADFROMFILE
                if ico:
                    _u32.SendMessageW(h, 0x0080, which, ico)                     # WM_SETICON
        return True

    def _unlayer(self, h):
        try:
            ex = _u32.GetWindowLongW(h, GWL_EXSTYLE)
        except Exception:
            return False
        if not ex & WS_EX_LAYERED:
            return False
        n = self._native()
        if n is not None:                          # pelo WinForms, para ele não pôr de volta depois
            try:
                from System import Action          # noqa: PLC0415 (só existe com o pythonnet carregado)

                def off():
                    n.AllowTransparency = False
                n.Invoke(Action(off))
            except Exception:
                pass
        ex = _u32.GetWindowLongW(h, GWL_EXSTYLE)
        if ex & WS_EX_LAYERED:
            _u32.SetWindowLongW(h, GWL_EXSTYLE, ex & ~WS_EX_LAYERED)
            _u32.SetWindowPos(h, None, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
        return True

    def center(self, w, h):
        """Janela de w x h pixels lógicos (multiplica pela escala da tela), no meio da área de trabalho e sem passar dela."""
        work = self._work_area()
        if not work:
            return False
        wx, wy, ww, wh = work
        s = self.scale
        w, h = int(w * s), int(h * s)
        if w > ww or h > wh:                       # tela pequena ou escala alta: quase toda a área, sem encostar nas bordas
            w, h = min(w, int(ww * 0.94)), min(h, int(wh * 0.94))
        return self.place(wx + (ww - w) // 2, wy + (wh - h) // 2, w, h)

    def place(self, x, y, w, h):
        if not self.hwnd:
            return False
        mw, mh = self._min()
        w, h = max(int(w), mw), max(int(h), mh)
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
