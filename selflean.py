"""O próprio WebDark em repouso enquanto você joga (usado pelo Modo game, gamemode.py).

Com o jogo confirmado e a janela do WebDark fora de uso, a interface (WebView2) quase some:
- a página fica com a meta de memória "baixa" do WebView2 (MemoryUsageTargetLevel.Low): o Edge solta caches e reservas;
- os processos do WebView2 ficam com prioridade abaixo do normal, prioridade de memória baixa e "eficiência" do
  Windows 11 (EcoQoS: núcleos econômicos e clock baixo) e o Windows ignora o pedido de timer fino deles. O processo
  do Python só perde o timer fino (sem EcoQoS): o vigia de temperatura e o próprio Modo game seguem no ritmo normal;
- com a janela escondida na bandeja, a página é suspensa (CoreWebView2.TrySuspendAsync): zero CPU. O WebView2 volta
  sozinho quando a janela aparece. Enquanto suspensa, nenhum script roda na página, então `held()` segura os avisos do
  Python (o evaluate_js do pywebview esperaria para sempre) e `flush` entrega o último de cada tipo depois;
- a página recebe `gm:lean` e para os intervalos e as animações enquanto não tem o foco (core.js).

Voltar a usar a janela (trazer para frente, abrir da bandeja) devolve tudo ao normal em até 1 s; o fim do jogo também.
Nada disso fica gravado: se o WebDark for fechado, os processos dele somem junto.
"""
import ctypes
import os
import threading
from ctypes import wintypes

import psutil

try:
    _u32 = ctypes.WinDLL("user32")
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _psapi = ctypes.WinDLL("psapi")
    _u32.GetForegroundWindow.restype = wintypes.HWND
    _u32.IsWindowVisible.argtypes = [wintypes.HWND]
    _u32.IsIconic.argtypes = [wintypes.HWND]
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
except (OSError, AttributeError):
    _u32 = _k32 = _psapi = None

_SET_INFO, _SET_QUOTA, _QUERY = 0x0200, 0x0100, 0x0400
_MEM_PRIO, _POWER_THROTTLING = 0, 4
_EXECUTION_SPEED = 0x1
_IGNORE_TIMER = 0x4          # PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION (Windows 11)
WEBVIEW_EXE = "msedgewebview2.exe"


class _Throttle(ctypes.Structure):
    _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]


def _proc_info(pid, cls, buf):
    h = _k32.OpenProcess(_SET_INFO | _SET_QUOTA | _QUERY, False, pid) if _k32 else None
    if not h:
        return False
    try:
        return bool(_k32.SetProcessInformation(h, cls, ctypes.byref(buf), ctypes.sizeof(buf)))
    finally:
        _k32.CloseHandle(h)


def throttle_mask(eco_on, timer):
    """Máscara do PROCESS_POWER_THROTTLING_STATE. eco_on: EcoQoS. timer: o Windows ignora o pedido de timer fino
    (timeBeginPeriod) desse processo. Com o ajuste "timer" global do WebDark ligado, o pedido de 1 ms que o
    WebView2/Chromium faz valeria para o PC inteiro durante o jogo; assim ele não conta."""
    m = (_EXECUTION_SPEED if eco_on else 0) | (_IGNORE_TIMER if timer else 0)
    return m, m


def eco(pid, on, timer=True):
    """EcoQoS (Windows 11; no 10 só pede clock mais baixo) e, com timer=True, ignorar o timer fino do processo.
    on=False volta ao padrão do Windows. O Windows 10 não conhece o bit do timer: aí tenta só o EcoQoS."""
    if not on:
        return _proc_info(pid, _POWER_THROTTLING, _Throttle(1, 0, 0))
    if timer and _proc_info(pid, _POWER_THROTTLING, _Throttle(1, *throttle_mask(True, True))):
        return True
    return _proc_info(pid, _POWER_THROTTLING, _Throttle(1, *throttle_mask(True, False)))


def ignore_timer(pid, on):
    """Só o bit do timer, sem EcoQoS (para o processo do Python, que precisa seguir no ritmo normal)."""
    return _proc_info(pid, _POWER_THROTTLING, _Throttle(1, *throttle_mask(False, True)) if on else _Throttle(1, 0, 0))


def mem_prio(pid, value):
    return _proc_info(pid, _MEM_PRIO, wintypes.ULONG(value))


def trim(pid):
    h = _k32.OpenProcess(_SET_QUOTA | _QUERY, False, pid) if _k32 else None
    if h:
        try:
            _psapi.EmptyWorkingSet(h)
        finally:
            _k32.CloseHandle(h)


def webview_pids():
    """Os processos do WebView2 do WebDark (filhos do próprio processo)."""
    try:
        kids = psutil.Process(os.getpid()).children(recursive=True)
    except psutil.Error:
        return []
    out = []
    for c in kids:
        try:
            if c.name().lower() == WEBVIEW_EXE:
                out.append(c.pid)
        except psutil.Error:
            pass
    return out


class SelfLean:
    """window: janela pywebview principal (ou None). frame: winframe.Frame (hwnd). emit: Api._emit."""

    def __init__(self, emit):
        self._emit = emit
        self._window, self._frame = None, None
        self._lock = threading.RLock()
        self._on, self._light, self._suspended = False, False, False
        self._pids = []
        self._held, self._n = {}, 0
        self._stop = threading.Event()

    def attach(self, window, frame):
        self._window, self._frame = window, frame

    @property
    def active(self):
        return self._on

    # ---- janela
    def _hwnd(self):
        return getattr(self._frame, "hwnd", None)

    def _hidden(self):
        h = self._hwnd()
        return bool(h and _u32 and not _u32.IsWindowVisible(h))

    def _in_use(self):
        h = self._hwnd()
        return bool(h and _u32 and _u32.IsWindowVisible(h) and not _u32.IsIconic(h) and _u32.GetForegroundWindow() == h)

    def _wv(self):
        try:
            return self._window.native.browser.webview
        except AttributeError:
            return None

    def _ui(self, fn):
        """Roda `fn(webview)` na thread da janela. False se não deu (pywebview sem WebView2, janela fechando)."""
        wv = self._wv()
        if wv is None:
            return False
        try:
            from System import Action
            wv.Invoke(Action(lambda: fn(wv)))
            return True
        except Exception:
            return False

    # ---- ligar / desligar
    def start(self):
        with self._lock:
            if self._on:
                return
            self._on = True
            self._stop.clear()
        self._emit("gm:lean", {"on": True})
        threading.Thread(target=self._loop, daemon=True, name="selflean").start()

    def stop(self):
        with self._lock:
            if not self._on:
                return
            self._on = False
            self._stop.set()
        self._wake()
        self._heavy(False)
        self._emit("gm:lean", {"on": False})

    def _loop(self):
        while not self._stop.is_set():
            try:
                if self._in_use():
                    self._wake()
                    self._heavy(False)
                else:
                    self._heavy(True)
                    if self._hidden():
                        self._sleep()
                    else:
                        self._wake()
            except Exception:
                pass
            self._stop.wait(1.0)

    def _heavy(self, light):
        """light=True: meta de memória baixa, prioridades baixas e EcoQoS nos processos do WebView2."""
        with self._lock:
            if light == self._light:
                return
            self._light = light

        def level(wv):
            from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as L
            if wv.CoreWebView2 is not None:
                wv.CoreWebView2.MemoryUsageTargetLevel = L.Low if light else L.Normal

        self._ui(level)
        pids = webview_pids() if light else self._pids
        self._pids = pids if light else []
        for pid in pids:
            try:
                psutil.Process(pid).nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if light else psutil.NORMAL_PRIORITY_CLASS)
            except (psutil.Error, AttributeError):
                pass
            eco(pid, light)
            mem_prio(pid, 2 if light else 5)
            if light:
                trim(pid)
        ignore_timer(os.getpid(), light)               # o Python também não segura timer fino enquanto você joga

    def _sleep(self):
        with self._lock:
            if self._suspended:
                return
            self._suspended = True                    # antes do Invoke: avisos daqui em diante ficam guardados

        def go(wv):
            if wv.CoreWebView2 is not None and not wv.Visible:
                wv.CoreWebView2.TrySuspendAsync()

        if not self._ui(go):
            self._wake()

    def _wake(self):
        with self._lock:
            if not self._suspended:
                return

        def go(wv):
            if wv.CoreWebView2 is not None and wv.CoreWebView2.IsSuspended:
                wv.CoreWebView2.Resume()

        self._ui(go)
        with self._lock:
            self._suspended = False
            held, self._held = self._held, {}
        for ev, payload in held.values():
            self._emit(ev, payload)

    def held(self, event, payload):
        """Chamada pelo Api._emit: True se a página está suspensa e o aviso ficou guardado para depois."""
        with self._lock:
            if not self._suspended:
                return False
            self._n += 1
            key = event if event != "gm:toast" else f"gm:toast:{self._n}"   # avisos: todos; o resto: o último
            self._held.pop(key, None)                  # o último de cada tipo, na ordem em que chegou
            self._held[key] = (event, payload)
            return True

    def shutdown(self):
        """Fechando o WebDark: a página precisa rodar para fechar direito."""
        self._stop.set()
        self._wake()
