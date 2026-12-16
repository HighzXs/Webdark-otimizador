"""Dock e barra do topo estilo macOS (ArcDockWin, beta) que viajam dentro do WebDark.

O ArcDockWin é um programa à parte, escrito em Rust (MIT, ver dock/LICENSE-ArcDockWin.txt). O WebDark leva o
`arcdockwin.exe` dentro do próprio .exe (pasta `dock/` no build) e cuida de tudo: instala, liga, desliga, atualiza,
remove e muda as opções. Nada disso roda sozinho: o usuário liga na tela Dock.

Onde as coisas ficam (as mesmas do Instalar.bat do pacote original, então os dois convivem):
  programa   %LOCALAPPDATA%\\Programs\\ArcDockWin\\arcdockwin.exe
  opções     %APPDATA%\\ArcDockWin\\settings.txt, animation.txt, anim_custom.txt  (linhas chave=valor)
O dock guarda as opções na memória e grava o arquivo inteiro a cada mudança dele. Por isso este módulo só mexe nos
arquivos com o dock fechado (apply() fecha, grava e abre de novo).

Fechar: WM_CLOSE na janela dele, que é o "Sair" do menu. O processo vigia (o mesmo exe com --guard) devolve a barra
de tarefas do Windows. Matar o dock à força faz o vigia reabrir ele quando ele tinha mais de 1 minuto de vida, então
a força só entra se o pedido educado falhar, e depois disso pedimos de novo para fechar o que o vigia reabriu.
"""
import ctypes
import hashlib
import os
import shutil
import subprocess
import sys
import time
import winreg
from ctypes import wintypes

import psutil

NAME = "arcdockwin.exe"
WINDOW_CLASS = "ArcDockWin"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "ArcDockWin"
WM_CLOSE = 0x0010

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


def install_dir():
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local"), "Programs", "ArcDockWin")


def installed_exe():
    return os.path.join(install_dir(), NAME)


def cfg_dir():
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser(r"~\AppData\Roaming"), "ArcDockWin")


def available():
    """O .exe do dock veio junto com este WebDark?"""
    return os.path.isfile(bundled_exe())


def installed():
    return os.path.isfile(installed_exe())


_SHA = {}


def _sha(path):
    """SHA-256 do arquivo; refeito só se o tamanho ou a data mudou (a tela chama isto a cada poucos segundos)."""
    try:
        st = os.stat(path)
    except OSError:
        return ""
    key = (path, st.st_size, st.st_mtime_ns)
    if key in _SHA:
        return _SHA[key]
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return ""
    _SHA.clear()
    _SHA[key] = h.hexdigest()
    return _SHA[key]


def outdated():
    """Instalado, mas diferente do que veio no WebDark. Só dá para dizer "diferente": quem compilou o dock por conta
    própria também cai aqui, por isso a tela pergunta antes de trocar."""
    return available() and installed() and _sha(bundled_exe()) != _sha(installed_exe())


# ---------------------------------------------------------------------------------------- processos
def _procs(main_only=False):
    out = []
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info["name"] or "").lower() != NAME:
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
    return bool(_procs(main_only=True))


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
        if buf.value == WINDOW_CLASS:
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


def _run_value():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, RUN_NAME)[0]
    except OSError:
        return ""


def _set_run(path):
    """Grava (path) ou apaga (None) a chave de abrir com o Windows."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if path:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, f'"{path}"')
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except FileNotFoundError:
                    pass
    except OSError:
        pass


def set_autostart(on):
    """Liga ou desliga o "abrir com o Windows" (o dock também escreve isto sozinho quando abre)."""
    _write_kv("settings.txt", {"autostart": "1" if on else "0"})
    _set_run(installed_exe() if on else None)


def _run_path():
    """O .exe que a chave Run abre, ou "" (a linha pode ter aspas)."""
    v = _run_value().strip()
    if v.startswith('"'):
        return v[1:v.find('"', 1)] if v.find('"', 1) > 0 else v[1:]
    return v.split(" --")[0].strip()


def existing_elsewhere():
    """Caminho de um arcdockwin.exe que não é o da pasta padrão do WebDark: aberto agora ou na inicialização.
    Quem usava o dock antes (pacote do amigo em outra pasta, compilado à mão) cai aqui."""
    std = os.path.normcase(os.path.abspath(installed_exe()))
    cands = []
    for p in _procs(main_only=True):
        try:
            cands.append(p.exe())
        except psutil.Error:
            pass
    cands.append(_run_path())
    for c in cands:
        if c and os.path.isfile(c) and os.path.normcase(os.path.abspath(c)) != std:
            return c
    return ""


def adopt():
    """Troca o dock que o usuário já tinha (em outra pasta) pelo do WebDark, na pasta padrão. As opções e os apps fixados
    ficam (moram em %APPDATA%). O exe antigo não é apagado. -> (ok, mensagem)"""
    old = existing_elsewhere()
    if not old:
        return False, "Não achei outro dock neste PC."
    was = running()
    run_old = _run_path() and os.path.normcase(os.path.abspath(_run_path())) == os.path.normcase(os.path.abspath(old))
    ok, msg = install(False)
    if not ok:
        return False, msg
    if run_old:
        _set_run(installed_exe())                    # o abrir com o Windows passa a abrir o novo
    if was and not start():
        return False, "Troquei, mas o dock não abriu. Tente ligar de novo."
    return True, f"Pronto: agora o WebDark cuida do dock. O antigo continua em {os.path.dirname(old)}, sem uso."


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
def install(and_start=True):
    """Copia o dock do WebDark para a pasta de programas e cria as opções que faltam. -> (ok, mensagem)"""
    if not available():
        return False, "Esta versão do WebDark veio sem o dock."
    if running() and not stop():
        return False, "Não consegui fechar o dock que está aberto."
    try:
        os.makedirs(install_dir(), exist_ok=True)
        shutil.copy2(bundled_exe(), installed_exe())
        os.makedirs(cfg_dir(), exist_ok=True)
        fresh = not os.path.exists(os.path.join(cfg_dir(), "settings.txt"))
        cfg_src = os.path.join(bundled_dir(), "config")
        if os.path.isdir(cfg_src):
            for n in os.listdir(cfg_src):                       # só o que falta: não pisa nas opções do usuário
                dst = os.path.join(cfg_dir(), n)
                if n.endswith(".txt") and not os.path.exists(dst):
                    shutil.copy2(os.path.join(cfg_src, n), dst)
        # O botão "Atualizar" do dock troca o programa pelo oficial. Aqui quem atualiza é o WebDark.
        _write_kv("settings.txt", {"auto_update": "0", **({"autostart": "0"} if fresh else {})})
    except OSError as e:
        return False, f"Não consegui instalar: {e.strerror or e}"
    if and_start and not start():
        return False, "Instalei, mas o dock não abriu. Tente ligar de novo."
    return True, "Dock instalada." if not and_start else "Dock ligada."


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
            "foreign": "" if installed() else existing_elsewhere(), "transparency_off": transparency_off(), "win11": win11(), "path": install_dir(), "size_mb": round(os.path.getsize(bundled_exe()) / 1048576, 1) if available() else 0, **kv}
