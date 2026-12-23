"""Troca entre o WebDark normal e a beta: o normal cede lugar enquanto a beta está aberta e volta quando ela fecha.

A beta segura o mutex `_BETA`. Os WebDarks normais (a partir desta versão) olham esse mutex e fecham sozinhos. Os mais
antigos (até a 1.4.9) não olham: a beta pergunta e encerra o processo, mas só se ele não tiver nada em andamento.
"""
import ctypes
import json
import os
import threading

import psutil

import paths
import version

_BETA = "Local\\FaxinaVarzea.Beta"
_SYNCHRONIZE = 0x00100000
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
_k32.CreateMutexW.restype = ctypes.c_void_p
_k32.OpenMutexW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
_k32.OpenMutexW.restype = ctypes.c_void_p
_k32.CloseHandle.argtypes = [ctypes.c_void_p]
_held = None
normal_exe = ""          # o WebDark normal que estava aberto: é ele que volta quando a beta fecha
keep = False             # a beta está só reabrindo como administrador: o normal não volta agora


def _memo():
    """Guarda o caminho do normal: a beta que reabre como administrador já não o vê rodando."""
    return os.path.join(paths.data_dir(), "normal.txt")


def _remember():
    global normal_exe
    try:
        if normal_exe:
            with open(_memo(), "w", encoding="utf-8") as f:
                f.write(normal_exe)
        else:
            with open(_memo(), encoding="utf-8") as f:
                normal_exe = f.read().strip()
    except OSError:
        pass


def _ask(text, yes_no=True):
    flags = (0x4 | 0x20 if yes_no else 0x30) | 0x40000          # MB_YESNO/ícone, sempre por cima
    return ctypes.windll.user32.MessageBoxW(None, text, "WebDark beta", flags) == 6


def beta_running():
    h = _k32.OpenMutexW(_SYNCHRONIZE, 0, _BETA)
    if h:
        _k32.CloseHandle(h)
    return bool(h)


def hold():
    global _held
    _held = _held or _k32.CreateMutexW(None, 0, _BETA)


def normal_processes():
    """WebDark normal em execução (o .exe instalado ou solto). A beta se chama WebDark-Beta.exe."""
    out = []
    for p in psutil.process_iter(["name", "exe"]):
        if (p.info["name"] or "").lower() == "webdark.exe" and p.pid != os.getpid():
            out.append(p)
    return out


def other_running():
    """A outra edição está aberta? (na beta, o normal; no normal, a beta)"""
    return bool(normal_processes()) if version.BETA else beta_running()


def records(name):
    """Os arquivos de "coisa em andamento" para desfazer na abertura: o desta edição e, se a outra não está aberta, o que
    ela deixou (foi encerrada à força, ou a pessoa não voltou a abrir)."""
    own = os.path.join(paths.data_dir(), name)
    other = os.path.join(paths.appdata(), paths.NORMAL if paths.FOLDER == paths.BETA else paths.BETA, name)
    return [own, other] if os.path.exists(other) and not other_running() else [own]


def pending_records(folder=None):
    """True se o Modo game do WebDark normal deixou coisa em andamento (processo pausado, serviço parado, plano de
    energia): encerrá-lo à força deixaria tudo assim."""
    base = folder or os.path.join(paths.appdata(), paths.NORMAL)
    if os.path.exists(os.path.join(base, "frozen.json")):      # congelado na mão na Memória (mem.Freezer)
        return True
    path = os.path.join(base, "gamemode.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return False
    return any(data.get(k) for k in ("procs", "recs", "power", "quiet", "calm"))


def take_over(ask=_ask):
    """Na abertura da beta. True = pode abrir."""
    global normal_exe
    procs = normal_processes()
    for p in procs:
        normal_exe = normal_exe or p.info.get("exe") or ""
    _remember()
    hold()                                   # primeiro o aviso: os normais novos fecham sozinhos
    if not procs:
        return True
    _, alive = psutil.wait_procs(procs, timeout=6)
    if not alive:
        return True
    while pending_records():
        if not ask("O WebDark normal está no meio de um jogo (tem coisa pausada ou parada).\n\n"
                   "Feche o jogo, ou saia do WebDark pelo ícone da bandeja. Tentar de novo?"):
            return False
    alive = [p for p in alive if p.is_running()]
    if not alive:
        return True
    if not ask("O WebDark normal está aberto. Fechar ele para abrir a beta?\n\nQuando a beta fechar, ele volta."):
        return False
    failed = False
    for p in alive:
        try:
            for child in p.children():               # o WebView2 dele
                if child.name().lower() == "msedgewebview2.exe":
                    child.terminate()
            p.terminate()
        except psutil.NoSuchProcess:
            pass
        except psutil.Error:
            failed = True
    if failed:
        ask("Não consegui fechar (ele está como administrador). Saia pelo ícone da bandeja e abra a beta de novo.",
            yes_no=False)
        return False
    psutil.wait_procs(alive, timeout=5)
    return True


def hand_back(launch):
    """Na saída da beta: solta o aviso e reabre o normal escondido, como o Windows abre no login."""
    global _held, normal_exe
    if keep:
        return
    if _held:
        _k32.CloseHandle(_held)
        _held = None
    if normal_exe and os.path.isfile(normal_exe):
        import installer
        try:
            if not installer.start_by_task(normal_exe):      # o instalado volta já como administrador
                launch([normal_exe, installer.AUTOSTART_ARG])
            os.remove(_memo())
        except Exception:
            pass
    normal_exe = ""                          # chamado duas vezes na saída: reabre uma só


def yield_when_beta(quit_app, every=3.0):
    """No WebDark normal: fecha quando a beta abrir."""
    def watch():
        stop = threading.Event()
        while not stop.wait(every):
            if beta_running():
                quit_app()
                return

    threading.Thread(target=watch, daemon=True, name="beta").start()
