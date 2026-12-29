"""Relatório de bug: junta os logs num .zip na Área de Trabalho para o usuário mandar num ticket do Discord.

Nada é enviado sozinho: o app só cria o arquivo, mostra onde está e abre o convite. O nome do usuário do Windows nos
caminhos e o nome do PC são trocados antes de gravar. Ficam de fora o que o usuário faz no PC: o histórico de uso
(usage.json), os apps fixados e os mais abertos da dock.
"""
import paths
import ctypes
import json
import os
import platform
import re
import subprocess
import sys
import threading
import time
import traceback
import winreg
import zipfile
from ctypes import wintypes

import psutil

import dock
from version import VERSION

DISCORD = "https://discord.gg/gxhr8Z3R9D"
_MAX_LOG = 200_000                       # bytes do fim de cada arquivo


def _appdata(*parts):
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), *parts)


def error_log():
    return _appdata(paths.FOLDER, "erros.log")


def log(text):
    """Guarda um erro do próprio WebDark (Python ou tela). Passando do limite, recomeça com o fim do anterior."""
    try:
        path = error_log()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > _MAX_LOG:
            keep = _tail(path)[_MAX_LOG // 2:]
            with open(path, "w", encoding="utf-8") as f:
                f.write(keep)
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{VERSION}] {str(text)[:4000]}\n")
    except OSError:
        pass


def install_hooks():
    """Erro que escapou de qualquer thread também vai para o erros.log."""
    old, old_thread = sys.excepthook, threading.excepthook

    def hook(kind, value, tb):
        log("".join(traceback.format_exception(kind, value, tb)))
        old(kind, value, tb)

    def thread_hook(args):
        log("".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)))
        old_thread(args)

    sys.excepthook, threading.excepthook = hook, thread_hook


def _tail(path):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - _MAX_LOG))
            return f.read().decode("utf-8-sig", "replace")
    except OSError:
        return ""


def clean(text):
    """Tira o nome do usuário (nos caminhos), a identificação da conta (SID) e o nome do PC."""
    text = re.sub(r"(?m)^\s*User( Name)?:.*\n", "", text)
    text = re.sub(r"S-1-5-21(-\d+)+", "SID", text)
    text = re.sub(r"(?i)(Users(?:\\\\|\\|/))[^\\/\"\r\n]+", r"\1USUARIO", text)
    for value, label in ((os.environ.get("COMPUTERNAME"), "PC"), (os.environ.get("USERNAME"), "USUARIO")):
        if value and len(value) >= 4 and value.lower() not in ("user", "usuario", "admin"):
            text = re.sub(rf"(?i)\b{re.escape(value)}\b", label, text)
    return text


def _reg(root, path, name):
    try:
        with winreg.OpenKey(root, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return "?"


def _dock_windows():
    """Janelas da dock e se estão escondidas de captura de tela (Meet, OBS, print)."""
    user32 = ctypes.windll.user32
    pids = {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in (dock.NAME, dock.OLD_NAME)}
    out = [f"processos: {len(pids)}"]
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lp):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids:
            name = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(hwnd, name, 128)
            if name.value.startswith((dock.WINDOW_CLASS, dock.OLD_CLASS)):
                aff = wintypes.DWORD()
                user32.GetWindowDisplayAffinity(hwnd, ctypes.byref(aff))
                out.append(f"{name.value} visivel={bool(user32.IsWindowVisible(hwnd))} captura=0x{aff.value:X}")
        return True

    user32.EnumWindows(proto(cb), 0)
    return "\n".join(out)


def _info():
    hklm = winreg.HKEY_LOCAL_MACHINE
    nt = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
    video = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    gpus = [_reg(hklm, f"{video}\\000{i}", "DriverDesc") for i in range(4)]
    s = dock.state()
    s.pop("opts", None)
    s.pop("effects", None)
    lines = [
        f"WebDark {VERSION} ({'exe' if getattr(sys, 'frozen', False) else 'código'})",
        f"Windows {platform.version()} {_reg(hklm, nt, 'DisplayVersion')} {_reg(hklm, nt, 'EditionID')}",
        f"CPU: {_reg(hklm, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0', 'ProcessorNameString')}",
        f"GPU: {', '.join(g for g in gpus if g != '?')}",
        f"RAM: {psutil.virtual_memory().total / 2**30:.1f} GB ({psutil.virtual_memory().percent}% em uso)",
        f"Monitores: {ctypes.windll.user32.GetSystemMetrics(80)}",
        f"Administrador: {bool(ctypes.windll.shell32.IsUserAnAdmin())}",
        "", "--- dock ---", *[f"{k}: {v}" for k, v in s.items()],
        "", "--- janelas da dock ---", _dock_windows(),
    ]
    return "\n".join(lines) + "\n"


def _crashes():
    """Travamentos recentes do WebDark ou da dock no Visualizador de Eventos."""
    try:
        r = subprocess.run(["wevtutil", "qe", "Application", "/q:*[System[(EventID=1000 or EventID=1002)]]", "/c:40",
                            "/rd:true", "/f:text"], capture_output=True, timeout=20, creationflags=0x08000000)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    events = r.stdout.decode("mbcs", "replace").split("Event[")
    return "".join("Event[" + e for e in events if re.search(r"(?i)webdark|lumina|arcdockwin", e))


def _files():
    for folder, names in (("webdark", ("erros.log", "thermal.log", "preferences.json", "settings.json", "services.json",
                                        "tweak_prev.json", "history.json")),
                          ("lumina", ("lumina.log", "lumina.old.log", "settings.txt", "animation.txt", "anim_custom.txt")),
                          ("arcdockwin", ("arcdockwin.log", "settings.txt"))):
        base = {"webdark": "FaxinaVarzea", "lumina": "Lumina", "arcdockwin": "ArcDockWin"}[folder]
        for n in names:
            yield f"{folder}/{n}", _appdata(base, n)


def _diagnosis():
    """O que o benchmark mediu e concluiu (famous.py, coleta.py, bench.py, score.py): o que a IA usa para ajudar."""
    base = paths.data_dir()
    for n in ("famous.json", "famous_trial.json", "bench.json", "score.json", "tweak_prev.json"):
        yield f"diagnostico/{n}", os.path.join(base, n)
    folder = os.path.join(base, "coletas")
    try:
        for n in sorted(os.listdir(folder))[-2:]:      # as duas últimas medições, segundo a segundo
            yield f"diagnostico/coletas/{n}", os.path.join(folder, n)
    except OSError:
        pass


def _without_usage(text):
    """As preferências sem o que veio da observação de uso (nomes dos programas avisados ou dispensados)."""
    try:
        data = json.loads(text)
        return json.dumps({k: v for k, v in data.items() if not k.startswith("rec_")}, ensure_ascii=False)
    except (ValueError, AttributeError):
        return ""


def desktop():
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)   # CSIDL_DESKTOPDIRECTORY (vale com OneDrive)
    return buf.value or os.path.expanduser("~")


def build(folder=None):
    """Cria o .zip e devolve o caminho."""
    path = os.path.join(folder or desktop(), f"WebDark-relatorio-{time.strftime('%Y%m%d-%H%M%S')}.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, make in (("info.txt", _info), ("travamentos.txt", _crashes)):
            try:
                z.writestr(name, clean(make()))
            except Exception:                    # um pedaço que falhe não pode impedir o resto do relatório
                z.writestr(name, clean(traceback.format_exc()))
        for name, src in _files():
            text = _tail(src)
            if name == "webdark/preferences.json":
                text = _without_usage(text)
            if text:
                z.writestr(name, clean(text))
        for name, src in _diagnosis():                 # inteiros: um JSON cortado no meio não serve
            try:
                with open(src, encoding="utf-8") as f:
                    z.writestr(name, clean(f.read()))
            except (OSError, UnicodeDecodeError):
                pass
    return path


def reveal(path):
    """Abre a pasta com o arquivo já selecionado."""
    subprocess.Popen(f'explorer.exe /select,"{path}"')
