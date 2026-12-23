"""Modo game: com um jogo aberto, deixa mais leves os apps que ficaram fora da tela, sem parar a chamada nem a música.

Como decide (mais detalhes em Otimizador/Backend/gamemode.py.md):
- Jogo: o programa da frente é um jogo se o Windows o conhece como jogo (GameConfigStore), se está numa pasta de jogos,
  ou se roda em tela cheia exclusiva. Sem isso, precisa de dois sinais médios: janela sem borda cobrindo o monitor,
  o Windows avisando "tela cheia" e a placa de vídeo trabalhando (3D >= 20%). O jogo dura enquanto o processo vive e a
  janela não fica minimizada.
- Na tela: percorre as janelas da frente para trás e marca, numa grade de 24 px por monitor, o que aparece de verdade.
  Um app está na tela se cobre 3% de algum monitor ou se é a janela da frente. App na tela não é mexido.
- Som: sessões de áudio do Windows (Core Audio). Em chamada = microfone ativo, ou o processo da voz do Discord com
  conexão UDP. Tocando = saída de som ativa com som nos últimos 15 s. Sem leitura de som, conta como em chamada e
  tocando (não pausa nada).
- Papéis (Chromium/Electron e Firefox): principal, interface/abas, GPU, rede, áudio, armazenamento, crashpad, CDM.
- Ações: "aliviar" = prioridade de memória baixa (2) e esvaziar o working set uma vez; "pausar" = suspender o
  processo e esvaziar. Nunca pausa o principal, a GPU, os serviços, o crashpad, nem processo com som ou microfone ativo.
- Registro: antes de mexer, grava cada processo em gamemode.json (PID, hora de criação, o que foi feito, prioridade
  antiga). Ao fim do jogo, ao desligar, ao fechar o WebDark e na próxima abertura (se ele foi morto) desfaz exatamente
  o que fez: retoma só o que ele mesmo pausou, uma vez.
"""
import collections
import ctypes
import json
import os
import re
import threading
import time
import winreg
from ctypes import byref, sizeof, wintypes

import psutil

import betaswap
import bgcalm
import gamepower
import gamequiet
import mem

MB = 1024 * 1024
TICK = 4.0                 # segundos entre leituras
DELAY = 8.0                # espera depois do jogo confirmado antes de mexer (o jogo ainda está carregando)
STAGGER = 0.25             # um processo por vez
COOLDOWN = 90.0            # depois que você abre um app, ele fica em paz por este tempo
RECORDS_VERSION = 1
# o que um perfil pode ligar durante o jogo (os de serviços e apps ficam em gamequiet.py)
OPTS = {"power": "Energia de jogo", "lean": "WebDark em repouso", "calm": "Segurar apps pesados", "wifi": "Wi-Fi sem picos",
        "updates": "Pausar o Windows Update", "sync": "Fechar a sincronização", "updaters": "Pausar atualizadores",
        "indexer": "Pausar a busca do Windows", "spooler": "Pausar a impressora", "phone": "Fechar Vincular ao Celular e Widgets",
        "chat": "Fechar apps de conversa"}
_LEVE = {"power", "lean"}
_NORMAL = _LEVE | {"calm", "updates", "sync", "updaters"}
PRESETS = {"leve": _LEVE, "normal": _NORMAL, "agressivo": set(OPTS)}
PROFILES = ("leve", "normal", "agressivo", "custom")
REOPEN = ("ask", "always", "never")
_OLD_OPTS = ("power", "lean", "wifi", "calm")          # interruptores soltos de antes dos perfis

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_u32 = ctypes.WinDLL("user32", use_last_error=True)
_dwm = ctypes.WinDLL("dwmapi")
_shell = ctypes.WinDLL("shell32")

_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.GetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_k32.K32EmptyWorkingSet.argtypes = [wintypes.HANDLE]
_u32.GetForegroundWindow.restype = wintypes.HWND
_u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_u32.IsWindowVisible.argtypes = [wintypes.HWND]
_u32.IsIconic.argtypes = [wintypes.HWND]
_u32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
_u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
_u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_u32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
_u32.MonitorFromWindow.restype = wintypes.HMONITOR
_u32.HungWindowFromGhostWindow.argtypes = [wintypes.HWND]
_u32.HungWindowFromGhostWindow.restype = wintypes.HWND
_dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
_shell.SHQueryUserNotificationState.argtypes = [ctypes.POINTER(ctypes.c_int)]
try:
    _u32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    _u32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
except AttributeError:                                  # Windows antigo
    pass


class _MI(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("rc", wintypes.RECT), ("wk", wintypes.RECT), ("fl", wintypes.DWORD)]


_u32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MI)]
_MONPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
_WNDPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

GROUPS = mem.GROUPS
EXE_GID = {exe: gid for gid, g in GROUPS.items() for exe in g[2]}
BROWSERS = {"chrome", "msedge", "opera", "brave", "firefox"}
NEVER_TOUCH = {"steam"}                                  # o overlay dos jogos usa a Steam
NEVER_SUSPEND = {"main", "gpu", "network", "audio", "storage", "crashpad", "video_capture", "utility", "cdm", "media"}
GAME_PATHS = mem.GAME_PATHS
NOT_GAMES = mem.NOT_GAMES | {"robloxstudiobeta.exe", "code.exe", "devenv.exe", "msedgewebview2.exe"}
SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


# ------------------------------------------------------------------ processos
def _fg():
    """(hwnd, pid) da janela da frente. Janela "fantasma" de um app travado/pausado vira a janela de verdade."""
    h = _u32.GetForegroundWindow()
    if not h:
        return None, 0
    cls = ctypes.create_unicode_buffer(32)
    _u32.GetClassNameW(h, cls, 32)
    if cls.value == "Ghost":
        h = _u32.HungWindowFromGhostWindow(h) or h
    pid = wintypes.DWORD()
    _u32.GetWindowThreadProcessId(h, byref(pid))
    return h, pid.value


def role_of(name, cmd):
    """Papel do processo pela linha de comando (Chromium/Electron/CEF e Firefox)."""
    s = " ".join(cmd or [])
    if name == "firefox.exe":
        if "-contentproc" not in s:
            return "main"
        kind = (cmd[-1] if cmd else "").lower()
        return {"tab": "renderer", "gpu": "gpu", "rdd": "media", "socket": "network", "utility": "utility"}.get(kind, "utility")
    m = re.search(r"--type=([\w-]+)", s)
    if not m:
        return "main"
    t = m.group(1)
    if t == "renderer":
        return "extension" if "--extension-process" in s else "renderer"
    if t == "gpu-process":
        return "gpu"
    if t == "crashpad-handler":
        return "crashpad"
    if t == "utility":
        sub = re.search(r"--utility-sub-type=([\w.]+)", s)
        sub = sub.group(1).lower() if sub else ""
        for key, role in (("network", "network"), ("audio", "audio"), ("storage", "storage"), ("cdm", "cdm"),
                          ("video_capture", "video_capture")):
            if key in sub:
                return role
        return "utility"
    return t


def _same(pid, ct):
    """O PID ainda é o mesmo processo (o Windows reaproveita PIDs)."""
    try:
        return abs(psutil.Process(pid).create_time() - ct) < 1
    except psutil.Error:
        return False


def _mem_prio_get(pid):
    h = _k32.OpenProcess(0x1000, False, pid)            # QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        v = wintypes.ULONG(0)
        return v.value if _k32.GetProcessInformation(h, 0, byref(v), 4) else None    # ProcessMemoryPriority
    finally:
        _k32.CloseHandle(h)


def _trim(pid):
    h = _k32.OpenProcess(0x0100 | 0x1000, False, pid)   # SET_QUOTA | QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        return bool(_k32.K32EmptyWorkingSet(h))
    finally:
        _k32.CloseHandle(h)


def _ws(pid):
    try:
        return psutil.Process(pid).memory_info().rss
    except psutil.Error:
        return 0


# ------------------------------------------------------------------ janelas
def _monitors():
    out = []

    def cb(h, *_):
        mi = _MI()
        mi.cb = sizeof(mi)
        if _u32.GetMonitorInfoW(h, byref(mi)):
            r = mi.rc
            out.append((r.left, r.top, r.right, r.bottom))
        return True

    _u32.EnumDisplayMonitors(None, None, _MONPROC(cb), 0)
    return out


def _windows():
    """Janelas de topo que aparecem de verdade, da frente para trás: [(pid, (l, t, r, b), style, hwnd)]."""
    out = []

    def cb(h, _):
        try:
            if not _u32.IsWindowVisible(h) or _u32.IsIconic(h):
                return True
            cloaked = wintypes.DWORD()
            _dwm.DwmGetWindowAttribute(h, 14, byref(cloaked), 4)              # DWMWA_CLOAKED
            if cloaked.value:
                return True
            ex = _u32.GetWindowLongPtrW(h, -20)
            st = _u32.GetWindowLongPtrW(h, -16)
            if (ex & 0x80 and not ex & 0x40000) or (ex & 0x20 and ex & 0x80000):   # tool window; overlay que deixa o clique passar
                return True
            cls = ctypes.create_unicode_buffer(64)
            _u32.GetClassNameW(h, cls, 64)
            if cls.value in SKIP_CLASSES:
                return True
            r = wintypes.RECT()
            if _dwm.DwmGetWindowAttribute(h, 9, byref(r), sizeof(r)) != 0:   # DWMWA_EXTENDED_FRAME_BOUNDS
                _u32.GetWindowRect(h, byref(r))
            if r.right - r.left < 50 or r.bottom - r.top < 50:
                return True
            pid = wintypes.DWORD()
            _u32.GetWindowThreadProcessId(h, byref(pid))
            out.append((pid.value, (r.left, r.top, r.right, r.bottom), st, h))
        except Exception:
            pass
        return True

    _u32.EnumWindows(_WNDPROC(cb), 0)
    return out


def coverage(wins, mons, step=24):
    """Fração de cada monitor que cada PID mostra de verdade (o que está por baixo de outra janela não conta).
    wins vem de cima para baixo (ordem Z). Atalho: se a janela mais alta que toca o monitor cobre ele inteiro
    (o jogo em tela cheia, o caso comum durante o jogo), ela leva 1.0 e a grade daquele monitor nem é percorrida."""
    seen = collections.Counter()
    for (L, T, R, B) in mons:
        top = next((w for w in wins if w[1][0] < R and w[1][2] > L and w[1][1] < B and w[1][3] > T), None)
        if top is not None:
            l, t, r, b = top[1]
            if l <= L and t <= T and r >= R and b >= B:
                seen[top[0]] = max(seen[top[0]], 1.0)
                continue
        total, hits = 0, collections.Counter()
        for y in range(T + step // 2, B, step):
            for x in range(L + step // 2, R, step):
                total += 1
                for pid, (l, t, r, b), *_ in wins:
                    if l <= x < r and t <= y < b:
                        hits[pid] += 1
                        break
        for pid, n in hits.items():
            seen[pid] = max(seen[pid], n / max(1, total))
    return seen


def _borderless_full(hwnd):
    """Janela sem barra de título cobrindo pelo menos 98% do monitor dela (jeito comum de jogo em "tela cheia")."""
    try:
        st = _u32.GetWindowLongPtrW(hwnd, -16)
        if st & 0x00C00000 == 0x00C00000:                                    # tem barra de título
            return False
        r = wintypes.RECT()
        _u32.GetWindowRect(hwnd, byref(r))
        mi = _MI()
        mi.cb = sizeof(mi)
        if not _u32.GetMonitorInfoW(_u32.MonitorFromWindow(hwnd, 2), byref(mi)):
            return False
        m = mi.rc
        iw = max(0, min(r.right, m.right) - max(r.left, m.left))
        ih = max(0, min(r.bottom, m.bottom) - max(r.top, m.top))
        return iw * ih >= 0.98 * (m.right - m.left) * (m.bottom - m.top)
    except Exception:
        return False


def _quns():
    st = ctypes.c_int(0)
    try:
        _shell.SHQueryUserNotificationState(byref(st))
    except Exception:
        return 0
    return st.value                                     # 2 = tela cheia, 3 = jogo em tela cheia exclusiva


_store = [0.0, set()]


def _game_store():
    """Executáveis que a Barra de Jogo do Windows já reconheceu como jogo. Lido de novo a cada 5 min."""
    if time.time() - _store[0] < 300:
        return _store[1]
    paths = set()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"System\GameConfigStore\Children") as k:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(k, sub) as s:
                        v = winreg.QueryValueEx(s, "MatchedExeFullPath")[0]
                        if v:
                            paths.add(str(v).lower())
                except OSError:
                    pass
    except OSError:
        pass
    _store[:] = [time.time(), paths]
    return paths


class _Gpu:
    """Uso 3D da placa de vídeo por um PID (contador do Windows). Sem o contador, devolve None."""

    def __init__(self):
        self.pid, self.q, self.c = None, None, None

    def load(self, pid):
        try:
            import win32pdh
            if pid != self.pid:
                if self.q:
                    win32pdh.CloseQuery(self.q)
                self.q = win32pdh.OpenQuery()
                self.c = win32pdh.AddEnglishCounter(self.q, rf"\GPU Engine(pid_{pid}_*engtype_3D)\Utilization Percentage")
                win32pdh.CollectQueryData(self.q)
                self.pid = pid
                return None                                 # a primeira leitura não tem valor
            win32pdh.CollectQueryData(self.q)
            items = win32pdh.GetFormattedCounterArray(self.c, win32pdh.PDH_FMT_DOUBLE)
            return sum(items.values())
        except Exception:
            self.pid = None
            return None


# ------------------------------------------------------------------ som
class _Audio:
    """Sessões de áudio por PID: saída e microfone ativos e se saiu som. Criado e usado só na thread do Modo game."""

    def __init__(self):
        self.ok, self._en, self._sessions, self._at = False, None, [], 0.0
        try:
            import comtypes
            from comtypes import CLSCTX_ALL, COMMETHOD, GUID, IUnknown
            from ctypes import HRESULT, POINTER, c_float, c_int, c_void_p
            from ctypes.wintypes import BOOL, DWORD, LPCWSTR, LPWSTR, UINT
            comtypes.CoInitializeEx(0x2)                    # COINIT_APARTMENTTHREADED, nesta thread

            class IAudioMeterInformation(IUnknown):
                _iid_ = GUID("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")
                _methods_ = [COMMETHOD([], HRESULT, "GetPeakValue", (["out"], POINTER(c_float)))]

            class IAudioSessionControl(IUnknown):
                _iid_ = GUID("{F4B1A599-7266-4319-A8CA-E70ACB11E8CD}")
                _methods_ = [COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(c_int))),
                             COMMETHOD([], HRESULT, "GetDisplayName", (["out"], POINTER(LPWSTR))),
                             COMMETHOD([], HRESULT, "SetDisplayName", (["in"], LPCWSTR), (["in"], POINTER(GUID))),
                             COMMETHOD([], HRESULT, "GetIconPath", (["out"], POINTER(LPWSTR))),
                             COMMETHOD([], HRESULT, "SetIconPath", (["in"], LPCWSTR), (["in"], POINTER(GUID))),
                             COMMETHOD([], HRESULT, "GetGroupingParam", (["out"], POINTER(GUID))),
                             COMMETHOD([], HRESULT, "SetGroupingParam", (["in"], POINTER(GUID)), (["in"], POINTER(GUID))),
                             COMMETHOD([], HRESULT, "RegisterAudioSessionNotification", (["in"], c_void_p)),
                             COMMETHOD([], HRESULT, "UnregisterAudioSessionNotification", (["in"], c_void_p))]

            class IAudioSessionControl2(IAudioSessionControl):
                _iid_ = GUID("{bfb7ff88-7239-4fc9-8fa2-07c950be9c6d}")
                _methods_ = [COMMETHOD([], HRESULT, "GetSessionIdentifier", (["out"], POINTER(LPWSTR))),
                             COMMETHOD([], HRESULT, "GetSessionInstanceIdentifier", (["out"], POINTER(LPWSTR))),
                             COMMETHOD([], HRESULT, "GetProcessId", (["out"], POINTER(DWORD))),
                             COMMETHOD([], HRESULT, "IsSystemSoundsSession"),
                             COMMETHOD([], HRESULT, "SetDuckingPreference", (["in"], BOOL))]

            class IAudioSessionEnumerator(IUnknown):
                _iid_ = GUID("{E2F5BB11-0570-40CA-ACDD-3AA01277DEE8}")
                _methods_ = [COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_int))),
                             COMMETHOD([], HRESULT, "GetSession", (["in"], c_int), (["out"], POINTER(POINTER(IAudioSessionControl))))]

            class IAudioSessionManager2(IUnknown):
                _iid_ = GUID("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
                _methods_ = [COMMETHOD([], HRESULT, "GetAudioSessionControl", (["in"], POINTER(GUID)), (["in"], DWORD), (["out"], POINTER(c_void_p))),
                             COMMETHOD([], HRESULT, "GetSimpleAudioVolume", (["in"], POINTER(GUID)), (["in"], DWORD), (["out"], POINTER(c_void_p))),
                             COMMETHOD([], HRESULT, "GetSessionEnumerator", (["out"], POINTER(POINTER(IAudioSessionEnumerator))))]

            class IMMDevice(IUnknown):
                _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
                _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID)), (["in"], DWORD), (["in"], c_void_p), (["out"], POINTER(POINTER(IUnknown)))),
                             COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], DWORD), (["out"], POINTER(c_void_p))),
                             COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(LPWSTR))),
                             COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(DWORD)))]

            class IMMDeviceCollection(IUnknown):
                _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
                _methods_ = [COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(UINT))),
                             COMMETHOD([], HRESULT, "Item", (["in"], UINT), (["out"], POINTER(POINTER(IMMDevice))))]

            class IMMDeviceEnumerator(IUnknown):
                _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
                _methods_ = [COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], c_int), (["in"], DWORD), (["out"], POINTER(POINTER(IMMDeviceCollection))))]

            self._I = (IAudioMeterInformation, IAudioSessionControl2, IAudioSessionManager2, CLSCTX_ALL)
            self._en = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), IMMDeviceEnumerator, CLSCTX_ALL)
            self.ok = True
        except Exception:
            self.ok = False

    def _refresh(self):
        """Lista as sessões de todos os dispositivos ativos (saída e microfone). Refeito a cada 30 s ou se der erro."""
        Meter, Ctl2, Mgr2, ctx = self._I
        out = []
        for flow in (0, 1):                                  # 0 = saída, 1 = microfone
            coll = self._en.EnumAudioEndpoints(flow, 1)     # DEVICE_STATE_ACTIVE
            for i in range(coll.GetCount()):
                try:
                    mgr = coll.Item(i).Activate(byref(Mgr2._iid_), ctx, None).QueryInterface(Mgr2)
                    se = mgr.GetSessionEnumerator()
                    for j in range(se.GetCount()):
                        c = se.GetSession(j)
                        out.append((flow, c.QueryInterface(Ctl2).GetProcessId(), c, c.QueryInterface(Meter)))
                except Exception:
                    pass
        self._sessions, self._at = out, time.time()

    def read(self):
        """{pid: {"out": saída ativa, "mic": microfone ativo, "peak": maior pico agora}} ou None se não deu para ler."""
        if not self.ok:
            return None
        try:
            if time.time() - self._at > 30:
                self._refresh()
            res = {}
            for flow, pid, ctl, meter in self._sessions:
                if not pid:
                    continue
                st = ctl.GetState()                              # 1 = ativa
                d = res.setdefault(pid, {"out": False, "mic": False, "peak": 0.0})
                if st == 1:
                    d["mic" if flow else "out"] = True
                    if not flow:
                        d["peak"] = max(d["peak"], meter.GetPeakValue())
            return res
        except Exception:
            self._at = 0                                        # sessão expirou: lista de novo na próxima
            return None


# ------------------------------------------------------------------ plano (sem efeito, testável)
def plan(gid, procs, call, playing, rule, no_suspend=False):
    """O que fazer com cada processo de um app que está fora da tela durante um jogo.
    procs: [{"pid", "role", "sound"}]; sound = sessão de áudio ou microfone ativos neste processo.
    Devolve {pid: "keep" | "light" | "suspend"}."""
    out = {p["pid"]: "keep" for p in procs}
    if rule == "keep" or gid in NEVER_TOUCH or gid not in GROUPS:
        return out
    if rule == "freeze":
        return {p["pid"]: "suspend" for p in procs} if GROUPS[gid][3] else out
    susp, light = set(), set()
    if gid == "discord":
        light = {"main", "gpu"}
        if not call:
            susp = {"renderer", "extension", "voice"}       # fora de chamada, a interface (onde mora a voz) pode pausar
    elif gid == "spotify":
        susp = {"renderer"}
        light = {"gpu"} if playing else {"main", "gpu", "cdm"}
    elif gid in BROWSERS:
        # nenhuma aba pausa sozinha: pausada, ela para de transmitir (Meet, Discord na web) e quem assiste vê tela preta.
        # Com o microfone em uso, nem alivia.
        if not call:
            light = {"renderer", "extension"} | (set() if playing else {"gpu"})
    else:
        light = {"main"}
    if no_suspend:
        light, susp = light | susp, set()
    for p in procs:
        r = p["role"]
        if p.get("sound"):                                   # som ou microfone ativos: não mexe nem no working set
            continue
        if r in susp and r not in NEVER_SUSPEND:
            out[p["pid"]] = "suspend"
        elif r in light or r in susp:
            out[p["pid"]] = "light"
    return out


def estimate_mb(actions, mbs):
    """Quanto deve liberar: quase tudo de quem pausa, uma parte de quem só fica mais leve (ele volta a usar)."""
    return round(sum(mbs.get(pid, 0) * (0.9 if a == "suspend" else 0.4 if a == "light" else 0) for pid, a in actions.items()))


def _records_file():
    return os.path.join(os.path.dirname(mem._data_file()), "gamemode.json")


# ------------------------------------------------------------------ controlador
class GameMode:
    """Uma thread lê a cada 4 s; outra, leve, olha a janela da frente a cada 0,3 s enquanto algo está mexido,
    para devolver na hora o app que você abriu. Nada aqui levanta erro para a Api."""

    def __init__(self, freezer, prefs, save, emit, lean=None, ask=None):
        self._fz, self._prefs, self._save_prefs, self._emit = freezer, prefs, save, emit
        self._ask = ask                    # pergunta na tela se reabre os apps fechados
        self._quiet = gamequiet.Quiet(save=self._locked_write)   # serviços e apps: registro em gamemode.json "quiet"
        self._qkey = None                  # (pid, ct) do jogo em que o gamequiet já agiu
        self.on_game = None                # (jogo, pids_com_som, perfil): "otimizar ao abrir o jogo" (autopt)
        self.on_returned = None            # [exes] fechados pelo autopt que voltaram sozinhos durante o jogo
        self._hooked = None
        self._owe = None                   # (pid, ct) do jogo minimizado: a pergunta espera ele fechar
        self._lean = lean                  # selflean.SelfLean: o próprio WebDark em repouso durante o jogo (ou None)
        self._pfail = False                       # a volta do plano já falhou (aviso dado uma vez)
        self._power, self._ptried = None, False   # energia de jogo: registro do gamepower.apply (gravado no gamemode.json)
        self._wifi, self._wtried = None, False    # netopt.WifiGame: Wi-Fi sem varredura de fundo (nada gravado)
        self._calm = bgcalm.BgCalm(save=lambda held: self._locked_write())   # apps pesados de fundo: registro em gamemode.json "calm"
        self._sound_pids = set()
        self._peak = 0                     # maior RAM liberada nesta partida (para o resumo no fim)
        self._lock = threading.RLock()
        self._stop, self._wake, self._scanned = threading.Event(), threading.Event(), threading.Event()
        self._recs = {}                    # pid -> {"ct", "gid", "role", "susp", "mprio", "ws0"}
        self._game = None                  # {"pid", "ct", "name", "exe", "since", "focus", "min"}
        self._cand, self._hits = None, 0
        self._cool, self._no_susp, self._played = {}, set(), {}
        self._pid_gid, self._last_sound = {}, {}
        self._roles, self._voice = {}, {}
        self._snap, self._sig, self._watched = None, None, 0.0
        self._log = collections.deque(maxlen=20)
        self._audio, self._gpu = None, _Gpu()
        self._can_trim = True
        self._migrate()
        self._recover()
        threading.Thread(target=self._loop, daemon=True, name="gamemode").start()
        threading.Thread(target=self._fg_loop, daemon=True, name="gamemode-fg").start()

    # ---- preferências
    def _cfg(self):
        g = self._prefs().get("gamemode") or {}
        rules = {gid: ("keep" if gid in NEVER_TOUCH else "auto") for gid in GROUPS}
        rules.update({k: v for k, v in (g.get("rules") or {}).items() if k in GROUPS and v in ("auto", "keep", "freeze")})
        for gid in NEVER_TOUCH:
            rules[gid] = "keep"
        return bool(g.get("on")), rules

    def _profile(self):
        """Perfil geral. Quem já tinha mexido nos interruptores soltos continua com eles, como Personalizado."""
        g = self._prefs().get("gamemode") or {}
        if g.get("profile") in PROFILES:
            return g["profile"]
        return "custom" if any(k in g for k in _OLD_OPTS) else "leve"

    def _custom(self):
        g = self._prefs().get("gamemode") or {}
        base = g.get("custom")
        if not isinstance(base, dict):
            base = {k: (g.get(k) is True) if k in ("wifi", "calm") else (g.get(k) is not False) if k in _LEVE else False
                    for k in _OLD_OPTS}
        return {k: base.get(k) is True for k in OPTS}

    def _game_profile(self):
        """O perfil que vale agora: o do jogo aberto, se a pessoa escolheu um para ele; senão o geral."""
        g = self._game
        own = (((self._prefs().get("gamemode") or {}).get("games") or {}).get(g["exe"]) or {}).get("profile") if g else None
        return own if own in PROFILES else self._profile()

    def _items(self, prof):
        return self._custom() if prof == "custom" else {k: k in PRESETS[prof] for k in OPTS}

    def _opts(self):
        return self._items(self._game_profile())

    def _migrate(self):
        """Versões antigas tinham "congelar sozinho" na Memória: vira o Modo game (Automático nos apps escolhidos)."""
        try:
            p = self._prefs()
            if "gamemode" in p or "mem_auto" not in p:
                return
            old = p.get("mem_auto") or {}
            chosen = set(old.get("groups") or [])
            p["gamemode"] = {"on": bool(old.get("on")),
                             "rules": {gid: ("auto" if gid in chosen or not chosen else "keep") for gid in GROUPS if gid not in NEVER_TOUCH}}
            p.pop("mem_auto", None)
            self._save_prefs()
        except Exception:
            pass

    # ---- registro
    def _locked_write(self):
        with self._lock:
            self._write()

    def _write(self):
        path = _records_file()
        try:
            calm = dict(self._calm.held) if getattr(self, "_calm", None) else {}
            quiet = self._quiet.record()
            if self._recs or self._power or calm or quiet:
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"version": RECORDS_VERSION, "procs": {str(k): v for k, v in self._recs.items()},
                               "power": self._power, "calm": calm, "quiet": quiet}, f)
                os.replace(tmp, path)
            elif os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    def _recover(self):
        """O WebDark (este ou a outra edição) foi fechado à força com algo mexido: desfaz agora."""
        paths_ = betaswap.records("gamemode.json")
        for path in paths_:
            self._recover_file(path)
        self._write()                                           # o que não voltou passa para o registro desta edição
        for path in paths_[1:]:
            try:
                os.remove(path)
            except OSError:
                pass
        if self._quiet.closed:                                  # os outros apps esperam a resposta da pessoa
            threading.Thread(target=self._reopen_unasked, daemon=True, name="gamemode-volta").start()

    def _recover_file(self, path):
        """Confere PID + hora de criação de cada processo antes de mexer."""
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            recs = data.get("procs") or {}
        except (OSError, ValueError, AttributeError):
            return
        power = data.get("power") if isinstance(data.get("power"), dict) else None
        if power:
            try:
                ok = gamepower.undo(power)                  # plano de energia de jogo que ficou ligado
            except Exception:
                ok = False
            if not ok:
                self._power = power                         # não voltou: guarda para tentar no fim do próximo jogo/fechamento
        for pid, r in recs.items():
            try:
                self._undo_rec(int(pid), r)
            except Exception:
                pass
        for pid, r in (data.get("calm") or {}).items():          # apps pesados que ficaram abaixo do normal
            if isinstance(r, dict):
                bgcalm.BgCalm.undo_one(pid, r)
        self._recs = {}
        try:
            self._quiet.load(data.get("quiet"))
            self._quiet.restore()                               # serviços e updaters voltam já
        except Exception:
            pass

    @staticmethod
    def _undo_rec(pid, r):
        if not _same(pid, r.get("ct", 0)):
            return
        if r.get("susp"):
            try:
                psutil.Process(pid).resume()                 # uma vez: só a pausa que o próprio Modo game fez
            except psutil.Error:
                pass
        if r.get("mprio"):
            mem._set_memory_priority(pid, int(r["mprio"]))

    def _undo(self, pid):
        with self._lock:
            r = self._recs.pop(pid, None)
            if r is None:
                return
            self._write()
        self._undo_rec(pid, r)

    def _restore(self, gid=None):
        with self._lock:
            pids = [p for p, r in self._recs.items() if gid is None or r["gid"] == gid]
        for p in pids:
            self._undo(p)
        return len(pids)

    def _act(self, pid, info, act):
        """Leva um processo ao estado `act` ("light" ou "suspend"), gravando antes de mexer. True se mudou algo."""
        with self._lock:
            if self._stop.is_set() or not self._game or self._cool.get(info["gid"], 0) > time.time():
                return False
            if not _same(pid, info["ct"]):
                return False
            r = self._recs.get(pid)
            cur = "suspend" if r and r["susp"] else "light" if r else "keep"
            if cur == act:
                return False
            if r is None:
                r = {"ct": info["ct"], "gid": info["gid"], "role": info["role"], "susp": False,
                     "mprio": _mem_prio_get(pid) or 5, "ws0": info["ws"]}
                self._recs[pid] = r
            if act == "suspend":
                r["susp"] = True
                self._write()                                   # grava antes de pausar
                try:
                    psutil.Process(pid).suspend()
                except psutil.Error:
                    r["susp"] = False
                    self._write()
                    return False
            else:
                if r["susp"]:                                   # de pausado para só mais leve
                    try:
                        psutil.Process(pid).resume()
                    except psutil.Error:
                        pass
                    r["susp"] = False
                self._write()
                mem._set_memory_priority(pid, 2)
            if self._can_trim:
                _trim(pid)
            return True

    # ---- leitura
    def _scan(self):
        now = time.time()
        procs = collections.defaultdict(list)
        for p in psutil.process_iter(["name"]):
            gid = EXE_GID.get((p.info["name"] or "").lower())
            if not gid:
                continue
            try:
                ct = p.create_time()
                key = (p.pid, ct)
                if key not in self._roles:
                    self._roles[key] = role_of(p.info["name"].lower(), p.cmdline())
                procs[gid].append({"pid": p.pid, "ct": ct, "role": self._roles[key], "ws": p.memory_info().rss, "gid": gid})
            except psutil.Error:
                pass
        alive = {(x["pid"], x["ct"]) for ps in procs.values() for x in ps}
        self._roles = {k: v for k, v in self._roles.items() if k in alive}
        self._pid_gid = {x["pid"]: gid for gid, ps in procs.items() for x in ps}

        if self._audio is None:
            self._audio = _Audio()
        snd = self._audio.read()
        self._sound_pids = {pid for pid, d in (snd or {}).items() if d.get("out") or d.get("mic")}
        if snd:
            for pid, d in snd.items():
                if d["out"] and d["peak"] > 0.0005:
                    self._last_sound[pid] = now

        # a voz do Discord: o processo que carrega discord_voice (procurado uma vez por processo)
        for x in procs.get("discord", []):
            key = (x["pid"], x["ct"])
            if x["role"] in ("renderer", "utility") and key not in self._voice:
                try:
                    self._voice[key] = any("discord_voice" in os.path.basename(m.path).lower()
                                           for m in psutil.Process(x["pid"]).memory_maps(grouped=True))
                except psutil.Error:
                    self._voice[key] = False
            if self._voice.get(key):
                x["role"] = "voice"
        self._voice = {k: v for k, v in self._voice.items() if k in alive}

        old = None
        try:
            old = _u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))        # pixels de verdade, só nesta thread
        except Exception:
            pass
        try:
            wins, mons = _windows(), _monitors()
        finally:
            if old:
                try:
                    _u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(old))
                except Exception:
                    pass
        cov = coverage(wins, mons)
        vis = {w[0] for w in wins}
        _, fgpid = _fg()

        apps = {}
        for gid in GROUPS:
            ps = procs.get(gid, [])
            pids = {x["pid"] for x in ps}
            for x in ps:
                d = (snd or {}).get(x["pid"]) or {}
                x["sound"] = bool(d.get("mic")) or (bool(d.get("out")) and now - self._last_sound.get(x["pid"], 0) < 15)
                if x["role"] == "renderer" and x["sound"]:
                    x["role"] = "media"
            if snd is None:                                    # sem leitura de som: não pausa nada
                call = playing = True
            else:
                call = any((snd.get(p) or {}).get("mic") for p in pids)
                if not call and gid == "discord":
                    for x in ps:
                        if x["role"] == "voice":
                            try:
                                call = any(c.type == 2 for c in psutil.Process(x["pid"]).net_connections(kind="udp"))
                            except psutil.Error:
                                pass
                playing = any((snd.get(p) or {}).get("out") and now - self._last_sound.get(p, 0) < 15 for p in pids)
            apps[gid] = {"procs": ps, "call": call, "playing": playing,
                         "on_screen": fgpid in pids or any(cov.get(p, 0) >= 0.03 for p in pids)}
        shown = {p for p, c in cov.items() if c >= 0.03} | {fgpid}
        return {"t": now, "apps": apps, "vis": vis, "fg": fgpid, "shown": shown,
                "sound": None if snd is None else self._sound_pids}

    # ---- jogo
    def _candidate(self):
        """O programa da frente, se parece jogo: (pid, ct, nome, exe) ou None. Barato: roda a cada 4 s."""
        hwnd, pid = _fg()
        if not pid or pid == os.getpid():
            return None
        try:
            p = psutil.Process(pid)
            name, exe, ct = p.name().lower(), (p.exe() or "").lower(), p.create_time()
        except psutil.Error:
            return None
        if name in NOT_GAMES or name in EXE_GID or "launcher" in name:
            return None
        q = _quns()
        if exe in _game_store() or any(h in exe for h in GAME_PATHS) or q == 3:
            return pid, ct, name, exe
        medium = (q == 2) + _borderless_full(hwnd)
        if medium >= 1:
            g = self._gpu.load(pid)
            if g is not None and g >= 20:
                medium += 1
        return (pid, ct, name, exe) if medium >= 2 else None

    def _start(self, c):
        pid, ct, name, exe = c
        nice = os.path.splitext(name)[0]
        self._game = {"pid": pid, "ct": ct, "name": nice, "exe": name, "path": exe, "since": time.time(), "focus": time.time(), "min": 0}
        self._cool, self._no_susp, self._played = {}, set(), {}
        self._peak, self._ptried, self._wtried = 0, False, False
        self._owe = None                                       # jogo aberto de novo: a pergunta fica para o fim
        self._remember_game(name, nice)
        try:
            self._can_trim = psutil.swap_memory().total >= 2 * 1024 * MB      # sem arquivo de paginação: só a prioridade
        except Exception:
            self._can_trim = False
        self._note(f"Jogo detectado: {nice}.", toast=True)

    def _end(self, why, wait=False):
        """wait=True: o jogo só foi minimizado ou ficou parado; tudo volta, mas a pergunta de reabrir espera ele fechar."""
        n = self._restore()
        p = self._extras_off()
        g, peak = self._game, self._peak
        self._game, self._cand, self._hits = None, None, 0
        if why:
            back = [x for x, ok in (("apps", n), ("plano de energia", p)) if ok]
            msg = why + (f" {' e '.join(back).capitalize()} de volta ao normal." if back else "")
            if g and peak >= 50:
                msg += f" Nesta partida ({_dur(time.time() - g['since'])}) o Modo game liberou até {_mb_txt(peak)}."
            self._note(msg, toast=bool(back))
        if not self._quiet.closed:
            return
        if wait and g and _same(g["pid"], g["ct"]):
            self._owe = (g["pid"], g["ct"])
        elif why:
            self._offer()

    # ---- reabrir o que foi fechado
    def _reopen_pref(self):
        v = (self._prefs().get("gamemode") or {}).get("reopen")
        return v if v in REOPEN else "ask"

    def _reopen_unasked(self):
        """Reabre o que não depende de resposta: tudo, se a pessoa escolheu sempre; senão só o que o "otimizar ao abrir o
        jogo" fechou, que ela não chegou a escolher na hora."""
        pref = self._reopen_pref()
        if pref == "always":
            self._quiet.reopen()
            return
        auto = self._quiet.auto_ids()
        if auto:
            self._quiet.reopen_only(auto)
        if pref == "never":
            self._quiet.forget()

    def _offer(self):
        auto = self._quiet.auto_ids()
        if auto:                                                    # fechados pelo "otimizar ao abrir": voltam sozinhos
            if self.on_returned is not None:
                came = self._quiet.returned()
                if came:
                    self.on_returned(came)
            def back():
                done = self._quiet.reopen_only(auto)
                if done:
                    self._note(f"Reabri: {', '.join(done)}.", toast=True)
                if self._quiet.closed:
                    self._offer()

            threading.Thread(target=back, daemon=True).start()
            return
        pref = self._reopen_pref()
        if pref == "never":
            self._quiet.forget()
        elif pref == "always":
            threading.Thread(target=self._reopen_now, daemon=True).start()
        elif self._ask is not None:
            apps = self._quiet.pending()
            if apps:
                self._ask(apps)

    def _reopen_now(self, ids=None):
        done = self._quiet.reopen(ids)
        if done:
            self._note(f"Reabri: {', '.join(done)}.", toast=True)
        return done

    def reopen_pending(self):
        """Para a tela ao abrir: apps que ficaram fechados de uma partida já encerrada e ainda sem resposta."""
        if self._game or self._owe or self._reopen_pref() != "ask":
            return []
        return self._quiet.pending()

    def reopen(self, ids, remember=False):
        """A resposta da caixa: `ids` = o que reabrir (lista vazia = nada). remember = não perguntar de novo."""
        if remember:
            self.set_reopen("always" if ids else "never")
        done = self._reopen_now(set(ids or []))
        return {"ok": True, "opened": done}

    def set_reopen(self, value):
        if value in REOPEN:
            self._set_cfg(reopen=value)
        return self.state()

    # ---- perfis
    def _set_cfg(self, **kv):
        p = self._prefs()
        g = dict(p.get("gamemode") or {})
        g.update(kv)
        p["gamemode"] = g
        self._save_prefs()

    def _remember_game(self, exe, name):
        """Guarda os últimos jogos vistos, para dar para escolher um perfil por jogo."""
        games = dict((self._prefs().get("gamemode") or {}).get("games") or {})
        old = games.pop(exe, {})
        games[exe] = {"name": name, "profile": old.get("profile") or ""}
        for k in [k for k, v in games.items() if not v.get("profile")][:-12]:      # os sem escolha: só os 12 últimos
            games.pop(k)
        self._set_cfg(games=games)

    def _reapply(self):
        """Mudou o perfil com o jogo aberto: devolve serviços e updaters e aplica de novo na próxima leitura."""
        self._ptried = self._wtried = False
        if self._game:
            self._quiet.restore()
        self._qkey = None
        self._wake.set()

    def set_profile(self, name):
        if name in PROFILES:
            kv = {"profile": name}
            prev = self._profile()
            if name == "custom" and prev != "custom" and not isinstance((self._prefs().get("gamemode") or {}).get("custom"), dict):
                kv["custom"] = {k: k in PRESETS[prev] for k in OPTS}     # Personalizado começa como o perfil em uso
            self._set_cfg(**kv)
            self._reapply()
        return self.state()

    def set_game_profile(self, exe, name):
        games = dict((self._prefs().get("gamemode") or {}).get("games") or {})
        if exe in games and (name in PROFILES or not name):
            games[exe] = dict(games[exe], profile=name or "")
            self._set_cfg(games=games)
            self._reapply()
        return self.state()

    def _quiet_tick(self, opts, scan):
        """Serviços, updaters e apps: uma vez por jogo aberto. Fora do lock do Modo game (parar serviço demora)."""
        g = self._game
        if not g or self._qkey == (g["pid"], g["ct"]) or self._stop.is_set():
            return
        self._qkey = (g["pid"], g["ct"])
        keys = {k for k, v in opts.items() if v}
        try:
            stopped = []
            if keys & set(gamequiet.SERVICES):
                if _is_admin():
                    stopped = self._quiet.stop_services(keys, self._stop)
                else:
                    self._note("Sem administrador: não dá para pausar serviços do Windows.")
            held = self._quiet.suspend(keys, scan["sound"], scan["shown"], self._stop)
            closed = self._quiet.close_apps(keys, scan["sound"], scan["shown"], self._stop)
        except Exception:
            return
        if stopped:
            self._note(f"Pausei {len(stopped)} serviço{'s' if len(stopped) != 1 else ''} do Windows até o jogo fechar.")
        if held:
            self._note("Atualizadores pausados até o jogo fechar.")
        if closed:
            self._note(f"Fechei durante o jogo: {', '.join(closed)}.", toast=True)

    def _hook_tick(self, scan):
        g = self._game
        if not g or self.on_game is None or self._hooked == (g["pid"], g["ct"]) or self._stop.is_set():
            return
        self._hooked = (g["pid"], g["ct"])
        args = (dict(g), set(scan.get("sound") or ()), self._game_profile())
        threading.Thread(target=self.on_game, args=args, daemon=True, name="autopt").start()

    def close_allowed(self, exe, label):
        """Fecha um programa liberado; só com o jogo ainda aberto."""
        if not self._game or self._stop.is_set():
            return False
        return self._quiet.close_one(exe, label)

    # ---- extras durante o jogo: energia de jogo e o WebDark em repouso
    def _extras(self, opts):
        """Com o jogo confirmado (passado o DELAY): liga o que estiver marcado e desliga o que foi desmarcado."""
        if opts["power"] and not self._ptried and not self._power:   # um registro antigo pendente vem antes
            self._ptried = True
            try:
                import health
                laptop = health.is_laptop()
            except Exception:
                laptop = True                                  # na dúvida, o caminho que não esquenta
            with self._lock:
                rec = None
                try:
                    rec = gamepower.apply(laptop)
                except Exception:
                    pass
                if rec:
                    self._power = rec
                    self._write()
            if rec:
                self._note(f"Energia de jogo: {gamepower.name(rec)} até o jogo fechar.")
        elif not opts["power"] and self._power and not self._pfail:
            self._power_off()                             # se falhar, tenta de novo só no fim do jogo
        if opts["wifi"] and not self._wtried:
            self._wtried = True
            n = self._wifi_on()
            if n:
                self._note("Wi-Fi sem varredura de fundo até o jogo fechar (menos picos de ping).")
        elif not opts["wifi"] and self._wifi is not None and self._wifi.active:
            self._wifi_off()
        if self._lean is not None:
            if opts["lean"] and not self._lean.active:
                self._lean.start()
            elif not opts["lean"] and self._lean.active:
                self._lean.stop()

    def _power_off(self):
        """Desfaz a energia de jogo. O registro só sai do gamemode.json depois que a volta deu certo:
        se o Windows recusar, ele fica e o WebDark tenta de novo (próximo fim de jogo ou próxima abertura)."""
        with self._lock:
            rec = self._power
        if not rec:
            return False
        try:
            ok = gamepower.undo(rec)
        except Exception:
            ok = False
        with self._lock:
            if ok and self._power is rec:
                self._power = None
            self._write()
        if not ok and not self._pfail:
            self._pfail = True                            # avisa uma vez, não a cada volta de 4 s
            self._note("Não consegui voltar o plano de energia de antes. Tento de novo ao fechar o WebDark.")
        if ok:
            self._pfail = False
        return ok

    def _wifi_on(self):
        with self._lock:
            try:
                import netopt
                if self._wifi is None:
                    self._wifi = netopt.WifiGame()
                return self._wifi.on()
            except Exception:
                return 0

    def _wifi_off(self):
        with self._lock:
            if self._wifi is not None:
                try:
                    self._wifi.off()
                except Exception:
                    pass

    def _calm_tick(self, opts):
        """Apps pesados de fundo (extra "calm"): uma leitura por volta do laço, só com o jogo confirmado.
        Com o lock: o shutdown (outra thread) não devolve as prioridades no meio de uma leitura."""
        g = self._game
        with self._lock:
            if self._stop.is_set():
                return
            if not opts["calm"] or not g:
                if self._calm.held:
                    self._calm.restore()
                return
            skip = set(self._pid_gid) | self._sound_pids          # o que o Modo game já cuida e quem está com som
            try:
                names = self._calm.tick(g["pid"], g.get("path") or "", skip)
            except Exception:
                return
        if names:
            self._note("Segurei em segundo plano (prioridade abaixo do normal até o jogo fechar): " + ", ".join(sorted(set(names))[:4]) + ".")

    def _extras_off(self):
        self._qkey = None
        lean_on = self._lean is not None and self._lean.active
        if lean_on:                                            # primeiro acorda a tela: a pergunta de reabrir usa ela
            try:
                self._lean.stop()
            except Exception:
                pass
        try:
            self._quiet.restore()
        except Exception:
            pass
        with self._lock:
            if self._calm.held:
                try:
                    self._calm.restore()
                except Exception:
                    pass
        self._wifi_off()
        return self._power_off()

    def _note(self, msg, toast=False):
        self._log.appendleft({"t": time.time(), "msg": msg})
        if toast:
            self._emit("gm:toast", {"msg": msg})

    # ---- laço
    def _loop(self):
        while not self._stop.is_set():
            try:
                self._tick()
            except Exception:
                pass
            self._wake.wait(TICK)
            self._wake.clear()

    def _tick(self):
        on, rules = self._cfg()
        if self._owe and not self._game and not _same(*self._owe):     # o jogo minimizado fechou de vez
            self._owe = None
            self._offer()
        if not on:
            if self._game or self._recs:
                self._end("Modo game desligado.")
            if time.time() - self._watched < 10:
                self._publish(self._scan(), rules, on)
            return
        now = time.time()
        if self._game:
            g = self._game
            if not _same(g["pid"], g["ct"]):
                self._end(f"{g['name']} fechado.")
        else:
            c = self._candidate()
            if c and self._cand and c[:2] == self._cand[:2]:
                self._hits += 1
            else:
                self._hits = 1 if c else 0
            self._cand = c
            if c and self._hits >= 2:
                self._start(c)
        if not self._game and time.time() - self._watched >= 10:
            return
        scan = self._scan()
        if self._game:
            g = self._game
            g["min"] = 0 if g["pid"] in scan["vis"] else g["min"] + 1
            if scan["fg"] == g["pid"]:
                g["focus"] = now
            # a GPU só importa depois de 60 s fora de foco: lê a partir de 30 s (a 1ª leitura do contador vem vazia)
            gpu = self._gpu.load(g["pid"]) if now - g["focus"] > 30 else None
            if g["min"] >= 3:
                self._end(f"{g['name']} minimizado.", wait=True)
            elif now - g["focus"] > 60 and gpu is not None and gpu < 5:
                self._end(f"{g['name']} parado em segundo plano.", wait=True)
        if self._game and now - self._game["since"] >= DELAY:
            opts = self._opts()
            self._extras(opts)
            self._reconcile(scan, rules)
            self._calm_tick(opts)
            self._quiet_tick(opts, scan)
            self._hook_tick(scan)
        self._publish(scan, rules, on)

    def _reconcile(self, scan, rules):
        frozen = self._fz.state()
        for gid, a in scan["apps"].items():
            if self._stop.is_set() or not self._game:
                return
            if not a["procs"]:
                continue
            # Spotify parou de tocar com a interface pausada: talvez precise dela para a próxima música. Volta e não pausa mais.
            if gid == "spotify" and a["playing"]:
                self._played[gid] = time.time()
            elif gid == "spotify" and self._played.get(gid) and time.time() - self._played[gid] > 10 and gid not in self._no_susp:
                with self._lock:
                    paused = [p for p, r in self._recs.items() if r["gid"] == gid and r["susp"]]
                if paused:
                    self._no_susp.add(gid)
                    for p in paused:
                        self._undo(p)
                    self._note("Spotify parou de tocar: a interface dele voltou.")
            off = not a["on_screen"] and gid not in frozen and self._cool.get(gid, 0) <= time.time()
            want = plan(gid, a["procs"], a["call"], a["playing"], rules.get(gid, "auto"), gid in self._no_susp) if off \
                else {x["pid"]: "keep" for x in a["procs"]}
            info = {x["pid"]: x for x in a["procs"]}
            changed = 0
            for pid, act in want.items():
                if act == "keep":
                    if pid in self._recs:
                        self._undo(pid)
                    continue
                if self._act(pid, info[pid], act):
                    changed += 1
                    time.sleep(STAGGER)
            if changed:
                self._note(f"{GROUPS[gid][0]}: {self._what(gid)}.")

    def _what(self, gid):
        with self._lock:
            rs = [r for r in self._recs.values() if r["gid"] == gid]
        s = sum(1 for r in rs if r["susp"])
        if s and s == len(rs) and rules_freeze(self._cfg()[1], gid):
            return "congelado"
        return f"{s} pausado{'s' if s != 1 else ''}, {len(rs) - s} mais leve{'s' if len(rs) - s != 1 else ''}" if s else "mais leve"

    def _fg_loop(self):
        """Você abriu um app mexido: devolve ele na hora e deixa em paz por um tempo."""
        while not self._stop.is_set():
            if not self._recs:
                self._stop.wait(1.0)
                continue
            self._stop.wait(0.3)
            try:
                _, pid = _fg()
                gid = self._pid_gid.get(pid)
                if gid and any(r["gid"] == gid for r in list(self._recs.values())):
                    with self._lock:
                        self._cool[gid] = time.time() + COOLDOWN
                    self._restore(gid)
                    self._note(f"{GROUPS[gid][0]} voltou ao normal: você abriu ele.", toast=True)
                    self._wake.set()
            except Exception:
                pass

    # ---- estado para a tela
    def _publish(self, scan, rules, on):
        now = time.time()
        frozen = self._fz.state()
        with self._lock:
            recs = dict(self._recs)
        freed, apps = 0, []
        for gid, (label, kind, _exes, _can, warn) in GROUPS.items():
            a = scan["apps"].get(gid) or {"procs": [], "call": False, "playing": False, "on_screen": False}
            ps = a["procs"]
            mine = [recs[x["pid"]] for x in ps if x["pid"] in recs]
            for x in ps:
                r = recs.get(x["pid"])
                if r:
                    freed += max(0, r["ws0"] - x["ws"])
            susp = sum(1 for r in mine if r["susp"])
            state = "frozen" if ps and susp == len(ps) else "partial" if susp else "light" if mine else "idle"
            want = plan(gid, ps, a["call"], a["playing"], rules.get(gid, "auto"), gid in self._no_susp)
            fr = frozen.get(gid)
            apps.append({
                "id": gid, "label": label, "kind": kind, "running": bool(ps), "on_screen": bool(a["on_screen"]),
                "audio": "call" if ps and a["call"] and gid == "discord" else "playing" if ps and a["playing"] else "",
                "rule": rules.get(gid, "auto"), "state": state, "warn": warn or None,
                "ram_mb": round(sum(x["ws"] for x in ps) / MB), "freeable_mb": estimate_mb(want, {x["pid"]: x["ws"] / MB for x in ps}),
                "frozen_until": (now + fr["left"]) if fr else None,
                "procs": [{"pid": x["pid"], "role": x["role"], "mb": round(x["ws"] / MB),
                           "state": ("suspended" if recs[x["pid"]]["susp"] else "light") if x["pid"] in recs else "kept"}
                          for x in sorted(ps, key=lambda x: -x["ws"])],
            })
        g = self._game
        if g:
            self._peak = max(self._peak, round(freed / MB))
        opts = self._items(self._profile())            # a tela mostra e edita o perfil geral
        cfg = self._prefs().get("gamemode") or {}
        snap = {"on": on, "admin": _is_admin(), "active": bool(g), "opts": opts,
                "profile": self._profile(), "active_profile": self._game_profile(), "reopen": self._reopen_pref(),
                "games": [{"exe": k, "name": v.get("name") or k, "profile": v.get("profile") or ""}
                          for k, v in reversed(list((cfg.get("games") or {}).items()))],
                "services": list(self._quiet.svc), "closed": [a["label"] for a in list(self._quiet.closed)],
                "power": gamepower.name(self._power) if self._power else None,
                "lean": bool(self._lean is not None and self._lean.active),
                "wifi": bool(self._wifi is not None and self._wifi.active),
                "calm": [v.get("name") for v in self._calm.held.values()],
                "game": {"name": g["name"], "exe": g["exe"], "since": g["since"]} if g else None,
                "freed_mb": round(freed / MB), "apps": apps, "log": list(self._log)}
        self._snap = dict(snap, _t=now)
        self._scanned.set()
        sig = json.dumps([on, bool(g), g and g["name"], opts, snap["profile"], snap["reopen"], snap["games"], snap["services"],
                          snap["closed"], snap["power"], snap["lean"], snap["wifi"], snap["calm"], [(x["id"], x["state"], x["rule"], x["running"], x["on_screen"], x["audio"]) for x in apps],
                          len(self._log) and self._log[0]["t"]])
        if sig != self._sig:
            self._sig = sig
            self._emit("gm:state", snap)

    # ---- Api
    def state(self):
        self._watched = time.time()
        if self._snap is None or time.time() - self._snap.get("_t", 0) > 6:
            self._scanned.clear()
            self._wake.set()
            self._scanned.wait(3)
        return self._snap or {"on": self._cfg()[0], "admin": _is_admin(), "active": False, "game": None,
                              "opts": self._items(self._profile()), "power": None, "lean": False, "wifi": False, "calm": [],
                              "profile": self._profile(), "active_profile": self._game_profile(), "reopen": self._reopen_pref(),
                              "games": [], "services": [], "closed": [],
                              "freed_mb": 0, "apps": [], "log": list(self._log)}

    def current_game(self):
        """O jogo detectado agora ({"name", "exe", "since", ...}) ou None. Só leitura; vale com o Modo game ligado."""
        g = self._game
        return dict(g) if g else None

    def set_on(self, on):
        p = self._prefs()
        g = dict(p.get("gamemode") or {})
        g["on"] = bool(on)
        p["gamemode"] = g
        self._save_prefs()
        self._note("Modo game ligado." if on else "Modo game desligado.")
        self._wake.set()
        return self.state()

    def set_opt(self, key, on):
        """Liga ou desliga um item do Personalizado (mexer num perfil pronto copia ele para o Personalizado)."""
        if key in OPTS:
            prof = self._profile()
            custom = self._items(prof)
            custom[key] = bool(on)
            self._set_cfg(custom=custom, profile="custom")
            self._note(f"{OPTS[key]}: {'ligado' if on else 'desligado'}.")
            self._reapply()
        return self.state()

    def set_rule(self, gid, rule):
        if gid in GROUPS and rule in ("auto", "keep", "freeze") and gid not in NEVER_TOUCH:
            if rule == "freeze" and not GROUPS[gid][3]:
                rule = "auto"
            p = self._prefs()
            g = dict(p.get("gamemode") or {})
            g["rules"] = {**(g.get("rules") or {}), gid: rule}
            p["gamemode"] = g
            self._save_prefs()
            self._restore(gid)                                 # a regra nova vale a partir da próxima leitura
            self._wake.set()
        return self.state()

    def preview(self):
        """Simulação: o que aconteceria se um jogo abrisse agora e cobrisse os apps. Não mexe em nada."""
        st = self.state()
        _, rules = self._cfg()
        out = []
        for a in st["apps"]:
            if not a["running"]:
                continue
            gid = a["id"]
            procs = [{"pid": x["pid"], "role": x["role"], "sound": x["role"] in ("media", "voice") and a["audio"] != ""} for x in a["procs"]]
            call, playing = a["audio"] == "call", a["audio"] in ("call", "playing")
            want = plan(gid, procs, call, playing, rules.get(gid, "auto"), gid in self._no_susp)
            mbs = {x["pid"]: x["mb"] for x in a["procs"]}
            gain = estimate_mb(want, mbs)
            out.append({"id": gid, "label": a["label"], "gain_mb": gain, "why": _why(gid, rules.get(gid, "auto"), call, playing, a),
                        "plan": [{"pid": x["pid"], "role": x["role"], "action": want.get(x["pid"], "keep"), "mb": x["mb"]} for x in a["procs"]]})
        return {"apps": out}

    def shutdown(self):
        self._stop.set()
        self._wake.set()
        self._restore()
        self._extras_off()
        if self._quiet.closed and not self._game:               # com o jogo aberto fica no registro para a próxima abertura
            self._reopen_unasked()


def _dur(s):
    m = max(1, int(s // 60))
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60:02d} min"


def _mb_txt(mb):
    return f"{mb / 1024:.1f} GB".replace(".", ",") if mb >= 1024 else f"{mb} MB"


def rules_freeze(rules, gid):
    return rules.get(gid) == "freeze"


def _why(gid, rule, call, playing, a):
    if gid in NEVER_TOUCH:
        return "O overlay dos jogos usa a Steam: o WebDark não mexe nela."
    if a.get("frozen_until"):
        return "Já está congelado na mão."
    if rule == "keep":
        return "Você escolheu Não mexer."
    if rule == "freeze":
        return "Congelar tudo: o app inteiro para enquanto você joga com ele fora da tela."
    tail = " Se ele ficar visível em outro monitor, nada muda."
    if gid == "discord":
        return ("Em chamada: a voz continua; só a janela e a GPU ficam mais leves." if call else
                "Fora de chamada: a interface pausa. Mensagens e chamadas chegam quando você abrir o Discord.") + tail
    if gid == "spotify":
        return ("Tocando: a música continua; a interface pausa." if playing else "Pausado: a interface pausa e o resto fica mais leve.") + tail
    if gid in BROWSERS:
        return ("Nenhuma aba pausa, para não derrubar chamada nem transmissão: só ficam mais leves.") + tail
    return "Fica mais leve." + tail


def _is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False
