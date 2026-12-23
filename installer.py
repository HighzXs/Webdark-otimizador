"""Instala o WebDark como aplicativo do Windows: copia o .exe para Arquivos de Programas, cria atalho no menu Iniciar
(aparece na pesquisa) e na Área de Trabalho, e registra em "Aplicativos instalados" para desinstalar.

Abre com o Windows por uma tarefa agendada, já como administrador. Por isso o .exe precisa ficar onde só administrador
escreve: numa pasta do usuário, qualquer programa trocaria o .exe e ganharia administrador no próximo login.
Até a 1.4.9 ficava em %LOCALAPPDATA%\\Programs\\WebDark, com a chave Run: migrate() faz a mudança."""
import ctypes
import contextlib
import os
import re
import shutil
import subprocess
import sys
import time
import winreg
from xml.sax.saxutils import escape

import pacote
from version import VERSION

NAME = "WebDark"
DISPLAY = "WebDark Otimizador"
_WIN = r"SOFTWARE\Microsoft\Windows\CurrentVersion"


def _machine(path, name, default):
    """Pasta do Windows pelo registro da máquina: as variáveis de ambiente qualquer programa do usuário muda."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return default


INSTALL_DIR = os.path.join(_machine(_WIN, "ProgramFilesDir", r"C:\Program Files"), NAME)
EXE = os.path.join(INSTALL_DIR, NAME + ".exe")
START_LNK = os.path.join(_machine(_WIN + r"\Explorer\Shell Folders", "Common Programs",
                                  r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs"), DISPLAY + ".lnk")
DESKTOP_LNK = os.path.join(_machine(_WIN + r"\Explorer\Shell Folders", "Common Desktop", r"C:\Users\Public\Desktop"), DISPLAY + ".lnk")
# até a 1.4.9 (por usuário)
OLD_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Programs", NAME)
OLD_EXE = os.path.join(OLD_DIR, NAME + ".exe")
OLD_START_LNK = os.path.join(os.environ.get("APPDATA") or "", r"Microsoft\Windows\Start Menu\Programs", DISPLAY + ".lnk")
UNINST_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall" + "\\" + NAME

_YES = 6


def _ask(text):
    return ctypes.windll.user32.MessageBoxW(None, text, DISPLAY, 0x04 | 0x20 | 0x40000) == _YES   # sim/não, ?, por cima


def _tell(text, error=False):
    ctypes.windll.user32.MessageBoxW(None, text, DISPLAY, (0x10 if error else 0x40) | 0x40000)


def _is_admin():
    import backend
    return backend.is_admin()


def _elevate(arg):
    import backend
    return backend.relaunch_as_admin(arg)


def _save_prefs(prefs):
    import settings
    settings.save(prefs)


def _take_over():
    """Fecha o WebDark que estiver aberto (até o escondido perto do relógio) e solta a vez. -> True se fechou."""
    import single
    ok = single.take(15)
    single.release()
    return ok


def _user_desktop():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders") as k:
            desk = winreg.QueryValueEx(k, "Desktop")[0]
    except OSError:
        desk = os.path.join(os.path.expanduser("~"), "Desktop")
    return desk


def _ver(text):
    return tuple(int(n) for n in re.findall(r"\d+", text or "")[:4]) or (0,)


def is_frozen():
    return bool(getattr(sys, "frozen", False))


def _same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(b)


def is_installed_copy():
    return _same(sys.executable, EXE)


def is_old_copy():
    """Instalado pelo jeito antigo, na pasta do usuário: falta migrate()."""
    return _same(sys.executable, OLD_EXE)


def is_installed():
    return is_installed_copy() or is_old_copy()


def _reg_version(root):
    try:
        with winreg.OpenKey(root, UNINST_KEY) as k:
            return winreg.QueryValueEx(k, "DisplayVersion")[0]
    except OSError:
        return "0"


def installed_version():
    """Versão registrada em "Aplicativos instalados", ou None se não está instalado."""
    if os.path.exists(EXE):
        return _reg_version(winreg.HKEY_LOCAL_MACHINE)
    if os.path.exists(OLD_EXE):
        return _reg_version(winreg.HKEY_CURRENT_USER)
    return None


def _has_key(root):
    try:
        with winreg.OpenKey(root, UNINST_KEY):
            return True
    except OSError:
        return False


def _was_installed():
    """True se o registro de "Aplicativos instalados" existe (mesmo que o .exe tenha sumido)."""
    return _has_key(winreg.HKEY_LOCAL_MACHINE) or _has_key(winreg.HKEY_CURRENT_USER)


def _q(s):
    return "'" + s.replace("'", "''") + "'"


def _shortcut(lnk, target):
    import backend
    backend.ps(f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_q(lnk)});$s.TargetPath={_q(target)};"
               f"$s.WorkingDirectory={_q(os.path.dirname(target))};$s.IconLocation={_q(target + ',0')};"
               f"$s.Description={_q(DISPLAY)};$s.Save()", timeout=30)


def _pin_dirs():
    pinned = os.path.join(os.environ.get("APPDATA") or "", r"Microsoft\Internet Explorer\Quick Launch\User Pinned")
    return [_user_desktop(), os.path.join(pinned, "TaskBar"), os.path.join(pinned, "StartMenu")]


def _repoint():
    """Atalhos da Área de Trabalho e fixados na barra que abriam o .exe antigo passam a abrir o novo."""
    import backend
    dirs = ",".join(_q(d) for d in _pin_dirs())
    backend.ps(f"$s=New-Object -ComObject WScript.Shell; foreach ($d in @({dirs})) {{"
               " Get-ChildItem -LiteralPath $d -Filter *.lnk -ErrorAction SilentlyContinue | ForEach-Object {"
               f" $l=$s.CreateShortcut($_.FullName); if ($l.TargetPath -eq {_q(OLD_EXE)}) {{ $l.TargetPath={_q(EXE)};"
               f" $l.WorkingDirectory={_q(INSTALL_DIR)}; $l.IconLocation={_q(EXE + ',0')}; $l.Save() }} }} }}", timeout=30)


def register(desktop=False):
    """Atalho no menu Iniciar e registro de desinstalação, para todos os usuários. Precisa de administrador."""
    os.makedirs(os.path.dirname(START_LNK), exist_ok=True)
    _shortcut(START_LNK, EXE)
    if desktop:
        _shortcut(DESKTOP_LNK, EXE)
    with winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, UNINST_KEY) as k:
        for name, val in (("DisplayName", DISPLAY), ("DisplayVersion", VERSION), ("Publisher", "WebDark"),
                          ("DisplayIcon", EXE + ",0"), ("InstallLocation", INSTALL_DIR),
                          ("UninstallString", f'"{EXE}" --uninstall')):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, val)
        for name, val in (("NoModify", 1), ("NoRepair", 1), ("EstimatedSize", os.path.getsize(EXE) // 1024)):
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, val)


def _registered():
    """True se o registro de desinstalação já está nesta versão e apontando para este .exe."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, UNINST_KEY) as k:
            return (winreg.QueryValueEx(k, "DisplayVersion")[0] == VERSION
                    and winreg.QueryValueEx(k, "DisplayIcon")[0] == EXE + ",0")
    except OSError:
        return False


def register_if_needed():
    """Na abertura: só refaz o atalho e o registro se a versão mudou ou o atalho sumiu. Antes rodava um PowerShell
    (WScript.Shell) em toda abertura, na hora em que a janela mais precisa de CPU."""
    if _is_admin() and not (os.path.exists(START_LNK) and _registered()):
        register()


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"          # só o jeito antigo; hoje é a tarefa
_APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
RUN_NAME = NAME
TASK = "WebDark"
AUTOSTART_ARG = "--autostart"          # abre escondido na bandeja (webapp.py), sem janela no meio do login


# ------------------------------------------------------------------ abrir com o Windows (tarefa agendada)
def _system(name):
    buf = ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetSystemDirectoryW(buf, 260)
    return os.path.join(buf.value, name)


def _schtasks(*args):
    """-> (código, texto)"""
    r = subprocess.run([_system("schtasks.exe"), *args], capture_output=True, stdin=subprocess.DEVNULL, creationflags=0x08000000, timeout=30)
    return r.returncode, r.stdout.decode("cp850", errors="replace")


def _session_user():
    """SID de quem está usando a tela. Numa conta comum, o administrador que autorizou é outra pessoa: a tarefa é de
    quem usa o PC (e aí abre sem administrador, porque a conta não tem)."""
    from ctypes import byref, wintypes
    wts, adv, k32 = ctypes.WinDLL("wtsapi32"), ctypes.WinDLL("advapi32"), ctypes.WinDLL("kernel32")
    wts.WTSQuerySessionInformationW.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
    wts.WTSFreeMemory.argtypes = [ctypes.c_void_p]
    k32.LocalFree.argtypes = [ctypes.c_void_p]

    def info(what):
        p, n = ctypes.c_void_p(), wintypes.DWORD()
        if not wts.WTSQuerySessionInformationW(None, 0xFFFFFFFF, what, byref(p), byref(n)):
            return ""
        try:
            return ctypes.wstring_at(p)
        finally:
            wts.WTSFreeMemory(p)
    name = info(7) + "\\" + info(5)                       # domínio e usuário da sessão atual
    sid, dom = ctypes.create_string_buffer(256), ctypes.create_unicode_buffer(256)
    n_sid, n_dom, kind, text = wintypes.DWORD(256), wintypes.DWORD(256), wintypes.DWORD(), ctypes.c_void_p()
    if (adv.LookupAccountNameW(None, name, sid, byref(n_sid), dom, byref(n_dom), byref(kind))
            and adv.ConvertSidToStringSidW(sid, byref(text))):
        try:
            return ctypes.wstring_at(text)
        finally:
            k32.LocalFree(text)
    return name


def _task_xml(user, enabled=True):
    """Pelo XML e não pelos argumentos do schtasks: o padrão dele não abre na bateria, fecha o programa depois de 3 dias
    e roda com prioridade baixa."""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Author>WebDark</Author><Description>Abre o WebDark perto do relógio quando você entra no Windows.</Description></RegistrationInfo>
  <Triggers><LogonTrigger><UserId>{escape(user)}</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{escape(user)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>HighestAvailable</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>Parallel</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <Enabled>{str(enabled).lower()}</Enabled>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>5</Priority>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(EXE)}</Command><Arguments>{AUTOSTART_ARG}</Arguments><WorkingDirectory>{escape(INSTALL_DIR)}</WorkingDirectory></Exec></Actions>
</Task>"""


def _task_state():
    """"on", "off" (está lá, mas a pessoa desligou) ou "" (não existe, ou abre outra coisa)."""
    code, xml = _schtasks("/query", "/tn", TASK, "/xml")
    if code or f"<Command>{escape(EXE)}</Command>".lower() not in xml.lower() or "HighestAvailable" not in xml:
        return ""
    return "off" if re.search(r"<Settings>.*<Enabled>false</Enabled>.*</Settings>", xml, re.S) else "on"


def _old_run():
    """A linha da chave Run do jeito antigo, ou ""."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            return winreg.QueryValueEx(k, RUN_NAME)[0]
    except OSError:
        return ""


def _drop_old_run():
    with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.DeleteValue(k, RUN_NAME)


def _old_run_refused():
    """A pessoa desligou o WebDark na lista de inicialização do Gerenciador de Tarefas (primeiro byte ímpar)."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _APPROVED) as k:
            data = winreg.QueryValueEx(k, RUN_NAME)[0]
        return bool(data and data[0] & 1)
    except (OSError, TypeError):
        return False


def autostart_on():
    """True se o WebDark abre com o Windows (pela tarefa, ou pela chave Run de quem ainda não mudou de pasta)."""
    return _task_state() == "on" or (is_old_copy() and bool(_old_run()))


def autostart_set(on, enabled=True):
    """Cria ou apaga a tarefa que abre o WebDark no login. Precisa de administrador. -> True se deu certo."""
    if not on:
        return _schtasks("/delete", "/tn", TASK, "/f")[0] == 0
    path = os.path.join(INSTALL_DIR, "tarefa.xml")      # aqui só administrador escreve: ninguém troca antes de ser lido
    try:
        with open(path, "w", encoding="utf-16") as f:
            f.write(_task_xml(_session_user(), enabled))
        return _schtasks("/create", "/tn", TASK, "/xml", path, "/f")[0] == 0
    except (OSError, subprocess.SubprocessError):
        return False
    finally:
        with contextlib.suppress(OSError):
            os.remove(path)


def ensure_autostart():
    """Abrir com o Windows fica ligado na cópia instalada: refaz a tarefa se sumiu ou abre outra coisa. Quem desligou no
    Agendador de Tarefas continua desligado."""
    if _is_admin() and not _task_state():
        autostart_set(True)


def start_by_task(exe):
    """Abre a cópia instalada escondida e já como administrador, sem aviso do Windows. -> False se não é ela ou não deu."""
    return _same(exe, EXE) and _schtasks("/run", "/tn", TASK)[0] == 0


# ------------------------------------------------------------------ instalar e mudar de pasta
def _install():
    """Levanta OSError se não conseguir. O jeito antigo só sai depois que o novo está inteiro."""
    fresh, enabled = not _was_installed(), not _old_run_refused()
    os.makedirs(INSTALL_DIR, exist_ok=True)
    staged = EXE + ".new"
    inner = pacote.install_files(INSTALL_DIR)    # a versão em pasta, que não passa por %TEMP% ao abrir (ver pacote.py)
    try:
        shutil.copyfile(inner, staged)           # copyfile (sem copiar permissões): o arquivo herda as da pasta
        for left in range(30, -1, -1):           # o programa que acabou de fechar ainda segura o arquivo por uns segundos
            try:
                os.replace(staged, EXE)
                break
            except PermissionError:
                if not left:
                    raise
                time.sleep(0.5)
    except OSError:
        with contextlib.suppress(OSError):
            os.remove(staged)
        raise
    register(desktop=fresh)                      # se a pessoa apagou o atalho da mesa, atualizar não traz de volta
    if fresh or _task_state() != "off":
        autostart_set(True, enabled)
    _leave_old_place()


def install():
    """Instala a versão que veio neste .exe. Precisa de administrador. -> True se deu certo."""
    try:
        _install()
        return True
    except OSError:
        _tell("Não consegui instalar. Se o WebDark estiver aberto, feche ele (inclusive pelo ícone perto do relógio) e "
              "tente de novo.", True)
        return False


def _leave_old_place():
    if not (os.path.isdir(OLD_DIR) or _has_key(winreg.HKEY_CURRENT_USER)):
        return
    _repoint()
    _drop_old_run()
    with contextlib.suppress(OSError):
        os.remove(OLD_START_LNK)
    with contextlib.suppress(OSError):
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINST_KEY)
    clean_old_dir()


def clean_old_dir():
    """Apaga o .exe antigo. Na mudança ele ainda está aberto; a cópia nova chama de novo depois. Só o que é nosso: a
    pasta fica se tiver outra coisa dentro."""
    for path in (OLD_EXE, OLD_EXE + ".new"):
        with contextlib.suppress(OSError):
            os.remove(path)
    with contextlib.suppress(OSError):
        os.rmdir(OLD_DIR)


def migrate(autostart):
    """Quem tinha o WebDark na pasta do usuário abriu ele como administrador: passa para Arquivos de Programas e abre de lá,
    sem perguntar nada. -> True se este processo deve sair. Se falhar, continua no lugar antigo como sempre foi."""
    try:
        if os.path.exists(EXE) and _ver(_reg_version(winreg.HKEY_LOCAL_MACHINE)) > _ver(VERSION):
            _leave_old_place()                   # já tem um mais novo instalado
        else:
            _install()
        launch_installed(AUTOSTART_ARG if autostart else "--elevated")
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def install_elevated():
    """--install: o .exe solto pediu administrador para se instalar."""
    if not _take_over():
        _tell("Feche o WebDark (inclusive pelo ícone perto do relógio) e tente de novo.", True)
    elif install():
        launch_installed("--elevated")


def launch_installed(*args):
    import backend
    exe = EXE if os.path.exists(EXE) else OLD_EXE
    subprocess.Popen([exe, *args], env=backend.fresh_start_env(), cwd=os.path.dirname(exe), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def offer(prefs):
    """Chamado ao abrir um .exe solto (ex.: Downloads). -> True se abriu a cópia instalada e este processo deve sair."""
    have = installed_version()
    if have is not None and _ver(have) >= _ver(VERSION):
        launch_installed()                     # já instalado (igual ou mais novo): abre o do menu Iniciar
        return True
    if have is None and prefs.get("install_asked") and not _was_installed():
        return False                           # recusou antes. Instalação quebrada (ex.: antivírus apagou o .exe) pergunta de novo
    text = (f"Atualizar o WebDark instalado ({have} → {VERSION})?" if have is not None else
            "Instalar o WebDark neste PC?\n\nEle vai aparecer na pesquisa do menu Iniciar e na Área de Trabalho, "
            "e abrir com o Windows, escondido perto do relógio. Você pode desinstalar em Configurações > Aplicativos.\n\n"
            "O Windows vai pedir permissão de administrador.")
    if have is None:
        prefs["install_asked"] = True
        _save_prefs(prefs)
    if not _ask(text):
        return False
    if _is_admin():
        install_elevated()
        return True
    return _elevate("--install")


def _rmdir_later(folder):
    """Comando que apaga a pasta depois que este processo fechar. Direto na linha, sem arquivo .bat: o comando roda como
    administrador, e um arquivo na pasta temporária qualquer programa trocaria."""
    return (f'"{_system("cmd.exe")}" /d /c "for /l %i in (1,1,30) do @if exist "{folder}" '
            f'(rmdir /s /q "{folder}" >nul 2>&1 & if exist "{folder}" ping 127.0.0.1 -n 2 >nul)"')


def uninstall():
    """Chamado por "Aplicativos instalados" (UninstallString). Apaga atalhos, tarefa, registro e a pasta do programa. As configurações em %APPDATA%\\FaxinaVarzea ficam (se reinstalar, volta como estava)."""
    if not _is_admin() and not is_old_copy():
        if not _elevate("--uninstall"):
            _tell("Para remover o WebDark, o Windows precisa da permissão de administrador.", True)
        return
    if not _ask("Desinstalar o WebDark Otimizador?"):
        return
    if not _take_over():
        _tell("Feche o WebDark antes de desinstalar (inclusive pelo ícone perto do relógio).", True)
        return
    for lnk in (START_LNK, DESKTOP_LNK, OLD_START_LNK, os.path.join(_user_desktop(), DISPLAY + ".lnk")):
        with contextlib.suppress(OSError):
            os.remove(lnk)
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        with contextlib.suppress(OSError):
            winreg.DeleteKey(root, UNINST_KEY)
    autostart_set(False)                       # deixa de abrir com o Windows
    _drop_old_run()
    clean_old_dir()
    _tell("WebDark desinstalado.")
    subprocess.Popen(_rmdir_later(OLD_DIR if is_old_copy() else INSTALL_DIR), cwd=_system(""), creationflags=0x08000000, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
