"""Lumina: dock e barra do topo estilo macOS (beta) que viajam dentro do WebDark.

A Lumina é um programa à parte, escrito em Rust: fork do ArcDockWin de claudsondouglas (MIT, ver
dock/LICENSE-Lumina.txt), em https://github.com/HighzXs/Lumina. O WebDark leva o `lumina.exe` dentro do próprio .exe
(pasta `dock/` no build) e cuida de tudo: instala, liga, desliga, atualiza, remove e muda as opções. Nada liga sozinho:
o usuário liga na tela Dock. Depois de instalada, ela se atualiza sozinha (maintain), separada da versão do WebDark.

Onde as coisas ficam:
  programa   %LOCALAPPDATA%\\Programs\\Lumina\\lumina.exe  (e versao.txt ao lado)
  opções     %APPDATA%\\Lumina\\settings.txt, animation.txt, anim_custom.txt  (linhas chave=valor)
A dock guarda as opções na memória e grava o arquivo inteiro a cada mudança dela. Por isso este módulo só mexe nos
arquivos com ela fechada (apply() fecha, grava e abre de novo).

Fechar: WM_CLOSE na janela dela, que é o "Sair" do menu. O processo vigia (o mesmo exe com --guard) devolve a barra
de tarefas do Windows. Matar à força faz o vigia reabrir a dock quando ela tinha mais de 1 minuto de vida, então
a força só entra se o pedido educado falhar, e depois disso pedimos de novo para fechar o que o vigia reabriu.

Quem tinha o ArcDockWin (o nome antigo) é migrado: migrate() na pasta padrão, adopt() em outra pasta.
"""
import ctypes
import functools
import os
import shutil
import subprocess
import sys
import threading
import time
import winreg
from ctypes import wintypes

import psutil

import updater

NAME = "lumina.exe"
WINDOW_CLASS = "Lumina"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "Lumina"
FOLDER = "Lumina"
REPO = "HighzXs/Lumina"
WM_CLOSE = 0x0010

# o nome antigo, para migrar quem já usa
OLD_NAME = "arcdockwin.exe"
OLD_CLASS = "ArcDockWin"
OLD_RUN = OLD_FOLDER = "ArcDockWin"

_LOCK = threading.RLock()          # a tela e a atualização sozinha não mexem na dock ao mesmo tempo


def _locked(fn):
    @functools.wraps(fn)
    def run(*a, **k):
        with _LOCK:
            return fn(*a, **k)
    return run

# Opções que a tela mostra. mode "on": ligado se a chave não existe (como o dock lê). mode "1": só liga com "1".
OPTIONS = [
    {"key": "topbar_enabled", "file": "settings.txt", "mode": "on", "label": "Barra do topo",
     "desc": "Relógio, CPU e RAM, bandeja e central de controle no alto da tela."},
    {"key": "autohide", "file": "settings.txt", "mode": "on", "label": "Esconder quando uma janela encosta",
     "desc": "A dock some quando uma janela chega nela e volta quando o mouse vai à borda de baixo."},
    {"key": "window_previews", "file": "settings.txt", "mode": "on", "label": "Prévia das janelas",
     "desc": "Passar o mouse num app aberto mostra uma miniatura das janelas dele."},
    {"key": "win_key_launcher", "file": "settings.txt", "mode": "on", "label": "Tecla Windows abre a busca",
     "desc": "A tecla Windows sozinha abre uma busca de apps, no estilo Spotlight."},
    {"key": "enabled", "file": "animation.txt", "mode": "on", "label": "Animação ao minimizar",
     "desc": "As janelas encolhem até o ícone do app na dock."},
    {"key": "light_anim", "file": "settings.txt", "mode": "1", "label": "Modo leve",
     "desc": "Animações mais simples. Ajuda em PCs fracos."},
    {"key": "liquid_glass", "file": "settings.txt", "mode": "1", "label": "Liquid Glass (beta)",
     "desc": "Vidro com brilho nas bordas. Ainda está sendo acertado."},
]
EFFECTS = [("block", "Bloco"), ("genie", "Gênio"), ("scale", "Escala")]


# ---------------------------------------------------------------------------------------- caminhos
def bundled_dir():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "dock")


def bundled_exe():
    return os.path.join(bundled_dir(), NAME)


def _programs(folder):
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local"), "Programs", folder)


def _roaming(folder):
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming"), folder)


def install_dir():
    return _programs(FOLDER)


def installed_exe():
    return os.path.join(install_dir(), NAME)


def old_exe():
    return os.path.join(_programs(OLD_FOLDER), OLD_NAME)


def cfg_dir():
    return _roaming(FOLDER)


def available():
    """O .exe do dock veio junto com este WebDark?"""
    return os.path.isfile(bundled_exe())


def installed():
    return os.path.isfile(installed_exe())


def _read(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read().strip()
    except OSError:
        return ""


def bundled_version():
    return _read(os.path.join(bundled_dir(), "version.txt"))


def installed_version():
    return _read(os.path.join(install_dir(), "versao.txt"))


def outdated():
    """Instalada e mais velha que a que veio no WebDark. Uma versão baixada depois (maintain) nunca volta atrás."""
    return available() and installed() and updater._ver(installed_version()) < updater._ver(bundled_version())


# ---------------------------------------------------------------------------------------- processos
def _procs(main_only=False, names=(NAME, OLD_NAME)):
    out = []
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() not in names:
                continue
            if main_only:
                try:
                    if "--guard" in p.cmdline():
                        continue
                except psutil.AccessDenied:          # não dá para ler: conta como o dock mesmo (mais seguro que fingir que fechou)
                    pass
            out.append(p)
        except psutil.Error:
            pass
    return out


def running():
    return bool(_procs(main_only=True, names=(NAME,)))


def _wait_gone(procs, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if not any(_alive(p) for p in procs):
            return True
        time.sleep(0.15)
    return not any(_alive(p) for p in procs)


def _alive(p):
    try:
        return p.is_running() and p.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


def _windows(pids):
    """Janelas da classe do dock que pertencem a esses processos."""
    user32 = ctypes.windll.user32
    found = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lp):
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, buf, 64)
        if buf.value in (WINDOW_CLASS, OLD_CLASS):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids:
                found.append(hwnd)
        return True

    user32.EnumWindows(enum_proc(cb), 0)
    return found


def _ask_close(procs):
    pids = {p.pid for p in procs}
    for hwnd in _windows(pids):
        ctypes.windll.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)


@_locked
def stop():
    """Fecha o dock e deixa a barra de tarefas do Windows de volta. -> True se não sobrou nenhum processo dele."""
    for _round in range(2):
        mains = _procs(main_only=True)
        if not mains:
            break
        first = mains[:1]
        _ask_close(first)
        if not _wait_gone(mains, 3.0):
            _ask_close(mains)                       # alguma janela não ouviu: pede a todas
        if not _wait_gone(mains, 4.0):
            for p in mains:                          # último recurso; o vigia devolve a barra e pode reabrir o dock
                try:
                    p.kill()
                except psutil.Error:
                    pass
            time.sleep(3.0)
    _wait_gone(_procs(), 4.0)                        # o vigia sai sozinho depois de devolver a barra
    for p in _procs():                               # sem dock aberto, o que sobrou é vigia sem o que vigiar
        try:
            p.kill()
        except psutil.Error:
            pass
    return not _procs()


def _launch(exe):
    try:
        subprocess.Popen(["explorer.exe", exe], close_fds=True)
    except OSError:
        subprocess.Popen([exe], cwd=os.path.dirname(exe), close_fds=True, creationflags=0x00000008 | 0x08000000)


@_locked
def start(wait=6.0):
    """Abre o dock instalado. Pede ao Explorer para abrir, assim ele roda com o nível normal do usuário mesmo se o
    WebDark estiver como administrador. -> True se ele subiu."""
    if not installed():
        return False
    if running():
        return True
    try:
        _launch(installed_exe())
    except OSError:
        return False
    end = time.time() + wait
    while time.time() < end:
        if running():
            return True
        time.sleep(0.2)
    return running()


# ---------------------------------------------------------------------------------------- opções (arquivos)
def _read_kv(name):
    out = {}
    try:
        with open(os.path.join(cfg_dir(), name), encoding="utf-8-sig") as f:
            for line in f:
                k, sep, v = line.strip().partition("=")
                if sep and k:
                    out[k.strip()] = v.strip()
    except OSError:
        pass
    return out


def _write_kv(name, updates):
    """Muda só as chaves pedidas; o resto do arquivo fica como estava."""
    os.makedirs(cfg_dir(), exist_ok=True)
    path = os.path.join(cfg_dir(), name)
    lines, seen = [], set()
    try:
        with open(path, encoding="utf-8-sig") as f:
            for raw in f:
                k, sep, _v = raw.rstrip("\r\n").partition("=")
                key = k.strip()
                if sep and key in updates:
                    lines.append(f"{key}={updates[key]}")
                    seen.add(key)
                elif raw.strip():
                    lines.append(raw.rstrip("\r\n"))
    except OSError:
        pass
    for k, v in updates.items():
        if k not in seen:
            lines.append(f"{k}={v}")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)


def _value(opt, kv):
    v = kv.get(opt["key"])
    return (v != "0") if opt["mode"] == "on" else (v == "1")


def read_options():
    """-> {"opts": [{key, label, desc, on}], "effect": "block", "effects": [[id, nome]], "autostart": bool}"""
    files = {n: _read_kv(n) for n in ("settings.txt", "animation.txt")}
    opts = [{"key": o["key"], "label": o["label"], "desc": o["desc"], "on": _value(o, files[o["file"]])} for o in OPTIONS]
    effect = files["animation.txt"].get("effect", "block")
    return {"opts": opts, "effect": effect if effect in dict(EFFECTS) else "block", "effects": [list(e) for e in EFFECTS],
            "autostart": bool(_run_value())}


def _run_value(name=RUN_NAME):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return ""


def _set_run(path, name=RUN_NAME):
    """Grava (path) ou apaga (None) a chave de abrir com o Windows."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if path:
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, f'"{path}"')
            else:
                try:
                    winreg.DeleteValue(k, name)
                except FileNotFoundError:
                    pass
    except OSError:
        pass


def set_autostart(on):
    """Liga ou desliga o "abrir com o Windows" (o dock também escreve isto sozinho quando abre)."""
    _write_kv("settings.txt", {"autostart": "1" if on else "0"})
    _set_run(installed_exe() if on else None)


def _run_path(name=RUN_NAME):
    """O .exe que a chave Run abre, ou "" (a linha pode ter aspas)."""
    v = _run_value(name).strip()
    if v.startswith('"'):
        return v[1:v.find('"', 1)] if v.find('"', 1) > 0 else v[1:]
    return v.split(" --")[0].strip()


def _same(a, b):
    return bool(a) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def existing_elsewhere():
    """Caminho de uma dock (Lumina ou o antigo ArcDockWin) fora das pastas padrão: aberta agora ou na inicialização.
    Quem usava antes (pacote em outra pasta, compilada à mão) cai aqui."""
    cands = []
    for p in _procs(main_only=True):
        try:
            cands.append(p.exe())
        except psutil.Error:
            pass
    cands += [_run_path(), _run_path(OLD_RUN)]
    for c in cands:
        if c and os.path.isfile(c) and not _same(c, installed_exe()) and not _same(c, old_exe()):
            return c
    return ""


def _migrated():
    """Marca de que o ArcDockWin da pasta padrão já virou Lumina. Mora nas opções, que ficam mesmo depois de Remover:
    assim a migração acontece uma vez só, sem precisar apagar o programa antigo."""
    return os.path.join(cfg_dir(), "migrado.txt")


def _old_pending():
    """Há um ArcDockWin na pasta padrão que ainda não foi trocado?"""
    return os.path.isfile(old_exe()) and not os.path.exists(_migrated())


def previous():
    """A dock que a pessoa já usa e ainda não é a Lumina do WebDark, ou ""."""
    return existing_elsewhere() or (old_exe() if _old_pending() else "")


def _drop_old_run():
    """O abrir com o Windows do ArcDockWin da pasta padrão passa para a Lumina (senão ligam as duas)."""
    if _same(_run_path(OLD_RUN), old_exe()):
        _set_run(installed_exe())
        _set_run(None, OLD_RUN)


def _copy_old_config():
    """Leva as opções, os apps fixados e o resto do ArcDockWin para a pasta nova, sem pisar no que já existe."""
    src = _roaming(OLD_FOLDER)
    if not os.path.isdir(src):
        return
    os.makedirs(cfg_dir(), exist_ok=True)
    for n in os.listdir(src):
        a, b = os.path.join(src, n), os.path.join(cfg_dir(), n)
        if os.path.isfile(a) and not n.endswith((".log", ".tmp")) and not os.path.exists(b):
            shutil.copy2(a, b)


@_locked
def adopt():
    """Troca a dock que o usuário já tinha (em outra pasta) pela do WebDark, na pasta padrão. As opções e os apps
    fixados vão junto. O exe antigo não é apagado. -> (ok, mensagem)"""
    old = previous()
    if not old:
        return False, "Não achei outra dock neste PC."
    was = bool(_procs(main_only=True))
    names = [n for n in (RUN_NAME, OLD_RUN) if _same(_run_path(n), old)]
    ok, msg = install(False)
    if not ok:
        return False, msg
    if names:                                        # o abrir com o Windows passa a abrir a nova
        _set_run(None, OLD_RUN)
        _set_run(installed_exe())
    if was and not start():
        return False, "Troquei, mas a dock não abriu. Tente ligar de novo."
    return True, f"Pronto: agora o WebDark cuida da dock. A antiga continua em {os.path.dirname(old)}, sem uso."


@_locked
def migrate():
    """Quem tem o ArcDockWin na pasta padrão (instalado pelo WebDark ou pelo pacote) passa para a Lumina: mesmas opções,
    mesmo abrir com o Windows, e aberta se estava aberta. Sem perguntar, uma vez só. O programa antigo fica na pasta
    dele, sem uso. -> True se migrou."""
    if installed():
        _drop_old_run()                              # sobra de uma troca incompleta; não fecha nem abre nada
        return False
    if not (available() and _old_pending()):
        return False
    was = bool(_procs(main_only=True))
    ok, _msg = install(False)
    if not ok:
        if was:
            _launch(old_exe())
        return False
    if was:
        start()
    return True


@_locked
def apply(changes):
    """Muda opções. changes: {"chave": bool, "autostart": bool, "effect": "genie"}. Chaves desconhecidas são ignoradas.
    Com o dock aberto, fecha, grava e abre de novo (ele só lê as opções ao abrir). -> True se deu certo."""
    by_key = {o["key"]: o for o in OPTIONS}
    upd = {"settings.txt": {}, "animation.txt": {}}
    for k, v in (changes or {}).items():
        o = by_key.get(k)
        if o:
            val = bool(v)
            upd[o["file"]][k] = ("1" if val else "0")
    if (changes or {}).get("effect") in dict(EFFECTS):
        upd["animation.txt"]["effect"] = changes["effect"]
    was = running()
    if was and not stop():
        return False
    for name, u in upd.items():
        if u:
            _write_kv(name, u)
    if "autostart" in (changes or {}):
        set_autostart(bool(changes["autostart"]))
    return start() if was else True


# ---------------------------------------------------------------------------------------- instalar e tirar
def _put(source, version):
    """Põe `source` no lugar do exe instalado (a dock tem de estar fechada)."""
    os.makedirs(install_dir(), exist_ok=True)
    tmp = installed_exe() + ".new"
    shutil.copy2(source, tmp)
    os.replace(tmp, installed_exe())
    with open(os.path.join(install_dir(), "versao.txt"), "w", encoding="utf-8") as f:
        f.write(version)


@_locked
def install(and_start=True):
    """Copia a dock do WebDark para a pasta de programas e cria as opções que faltam. -> (ok, mensagem)"""
    if not available():
        return False, "Esta versão do WebDark veio sem a dock."
    if _procs(main_only=True) and not stop():
        return False, "Não consegui fechar a dock que está aberta."
    try:
        # nunca volta atrás: se a instalada é mais nova que a do pacote, fica ela
        if not installed() or updater._ver(installed_version()) <= updater._ver(bundled_version()):
            _put(bundled_exe(), bundled_version())
        _copy_old_config()
        os.makedirs(cfg_dir(), exist_ok=True)
        fresh = not os.path.exists(os.path.join(cfg_dir(), "settings.txt"))
        cfg_src = os.path.join(bundled_dir(), "config")
        if os.path.isdir(cfg_src):
            for n in os.listdir(cfg_src):                       # só o que falta: não pisa nas opções do usuário
                dst = os.path.join(cfg_dir(), n)
                if n.endswith(".txt") and not os.path.exists(dst):
                    shutil.copy2(os.path.join(cfg_src, n), dst)
        # O "Atualizar" da própria dock fica desligado: quem atualiza é o WebDark (maintain).
        _write_kv("settings.txt", {"auto_update": "0", **({"autostart": "0"} if fresh else {})})
        _drop_old_run()
        if os.path.isfile(old_exe()):
            with open(_migrated(), "w", encoding="utf-8") as f:
                f.write("ArcDockWin -> Lumina\n")
    except OSError as e:
        return False, f"Não consegui instalar: {e.strerror or e}"
    if and_start and not start():
        return False, "Instalei, mas a dock não abriu. Tente ligar de novo."
    return True, "Dock instalada." if not and_start else "Dock ligada."


def _replace(source, version):
    """Troca a dock instalada por `source` e reabre se estava aberta. -> True se trocou."""
    with _LOCK:
        was = running()
        if was and not stop():
            return False
        try:
            _put(source, version)
            return True
        except OSError:
            return False
        finally:
            if was:
                start()


def maintain():
    """Sozinho, na abertura do WebDark e a cada 6 h: migra o ArcDockWin e põe a Lumina na versão mais nova, seja a do
    GitHub (HighzXs/Lumina) ou a que veio neste WebDark. Só mexe em quem já tem a dock. -> True se mudou algo."""
    changed = migrate()
    if not installed():
        return changed
    have = max(installed_version(), bundled_version(), key=updater._ver)
    up = updater.check(repo=REPO, current=have, name=NAME)
    if up and up.sha256:
        path = updater.download(up)
        try:
            return _replace(path, up.version) or changed
        finally:
            updater.discard(path)
    if outdated():
        return _replace(bundled_exe(), bundled_version()) or changed
    return changed


def check_update():
    """Só procura: há Lumina mais nova no GitHub que a instalada e a que veio no WebDark? -> {"ok", "new", "msg"}."""
    have = max(installed_version(), bundled_version(), key=updater._ver)
    latest = updater.check(repo=REPO, current="0", name=NAME)     # "0": devolve a última mesmo que já seja a nossa
    if not latest:
        return {"ok": False, "new": "", "msg": "Não consegui consultar o GitHub. Veja a internet e tente de novo."}
    if updater._ver(latest.version) > updater._ver(have) and latest.sha256:
        return {"ok": True, "new": latest.version, "msg": f"Há uma versão nova da dock: {latest.version}."}
    return {"ok": True, "new": "", "msg": f"A dock já está na versão mais nova ({have})."}


@_locked
def uninstall():
    """Fecha, tira da inicialização e apaga o programa. As opções e os apps fixados ficam, para uma volta."""
    if running() and not stop():
        return False, "Não consegui fechar o dock."
    set_autostart(False)
    try:
        shutil.rmtree(install_dir())
    except FileNotFoundError:
        pass
    except OSError as e:
        return False, f"Não consegui apagar a pasta do dock: {e.strerror or e}"
    return True, "Dock removida. Suas opções ficaram guardadas."


def transparency_off():
    """O ajuste "Desligar efeitos de transparência" (ou o próprio Windows) está valendo? Sem ela o vidro da dock não desfoca."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "EnableTransparency")[0] == 0
    except OSError:
        return False


def win11():
    """O dock é feito para o Windows 11 (build 22000 ou mais)."""
    try:
        return sys.getwindowsversion().build >= 22000
    except AttributeError:
        return False


def state():
    kv = read_options() if installed() else {"opts": [], "effect": "block", "effects": [list(e) for e in EFFECTS], "autostart": False}
    return {"available": available(), "installed": installed(), "running": running(), "outdated": outdated(),
            "foreign": "" if installed() else previous(), "transparency_off": transparency_off(), "win11": win11(), "path": install_dir(), "size_mb": round(os.path.getsize(bundled_exe()) / 1048576, 1) if available() else 0, **kv}
