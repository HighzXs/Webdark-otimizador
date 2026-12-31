"""Faxina Várzea - lógica (sem interface)."""
import paths
import contextlib
import ctypes
import glob
import heapq
import json
import os
import sys
import re
import shutil
import struct
import subprocess
import threading
import time
import winreg
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import psutil

CREATE_NO_WINDOW = 0x08000000
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


# ----------------------------------------------------------------- utilidades
def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def fresh_start_env(base=None):
    """Ambiente para abrir o .exe de novo. Sem isto o PyInstaller acha que o novo processo é "filho" do atual,
    reaproveita a pasta temporária dele (que some quando ele fecha) e dá "Security validation failure"."""
    env = dict(os.environ if base is None else base)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def relaunch_as_admin(arg="--elevated"):
    """Reabre o programa pedindo UAC. Retorna True se o pedido foi enviado."""
    import sys
    if getattr(sys, "frozen", False):
        exe, params = sys.executable, arg
    else:
        exe = sys.executable
        params = f'"{os.path.abspath(sys.argv[0])}" {arg}'
    old = os.environ.get("PYINSTALLER_RESET_ENVIRONMENT")
    os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"          # o ShellExecute passa o ambiente deste processo pro novo
    try:
        r = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
    finally:
        if old is None:
            os.environ.pop("PYINSTALLER_RESET_ENVIRONMENT", None)
        else:
            os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = old
    return r > 32


def fmt_size(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def fixed_drives():
    out = []
    bitmask = ctypes.windll.kernel32.GetLogicalDrives()
    for i in range(26):
        if bitmask & (1 << i):
            root = f"{chr(65 + i)}:\\"
            if ctypes.windll.kernel32.GetDriveTypeW(root) == 3:  # DRIVE_FIXED
                out.append(root)
    return out


def disk_usage(root):
    total, used, free = shutil.disk_usage(root)
    return total, used, free


_low = threading.local()
BELOW_NORMAL_PRIORITY = 0x00004000


def ps_low_priority(on=True):
    """Nesta thread, os PowerShell das leituras de fundo rodam com prioridade baixa (não competem com o jogo nem com a janela)."""
    _low.on = bool(on)


def ps(script, timeout=120):
    """Roda PowerShell e devolve stdout (utf-8)."""
    full = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script
    flags = CREATE_NO_WINDOW | (BELOW_NORMAL_PRIORITY if getattr(_low, "on", False) else 0)
    r = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", full],
        capture_output=True, timeout=timeout, creationflags=flags,
    )
    return r.stdout.decode("utf-8", errors="replace")


def ps_stream(script):
    """Roda PowerShell e entrega linha a linha."""
    full = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script
    p = subprocess.Popen(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", full],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW,
    )
    for raw in p.stdout:
        yield raw.decode("utf-8", errors="replace").rstrip()
    p.wait()


def open_in_explorer(path):
    if os.path.isfile(path):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        os.startfile(path)


# ------------------------------------------------------------------- tamanhos
def dir_size(path, cancel=None, progress=None):
    """Soma o tamanho dos arquivos de `path` (sem seguir atalhos de pasta).
    `progress(pasta, arquivos, bytes)` (opcional) é chamado uma vez por pasta lida, com o que achou só nela.
    Quem lê um arquivo solto (path_size, scan_children) chama `progress(arquivo, 1, bytes, False)`."""
    total = 0
    stack = [path]
    while stack:
        if cancel is not None and cancel.is_set():
            break
        d = stack.pop()
        nf = nb = 0
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        st = e.stat(follow_symlinks=False)
                        if e.is_dir(follow_symlinks=False):
                            if st.st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT:
                                continue
                            stack.append(e.path)
                        else:
                            nf += 1
                            nb += st.st_size
                    except OSError:
                        pass
        except OSError:
            pass
        total += nb
        if progress is not None:
            progress(d, nf, nb)
    return total


def path_size(p, cancel=None, progress=None):
    try:
        if os.path.isfile(p):
            n = os.path.getsize(p)
            if progress is not None:
                progress(p, 1, n, False)
            return n
        if os.path.isdir(p):
            return dir_size(p, cancel, progress)
    except OSError:
        pass
    return 0


def scan_children(path, cancel=None, progress=None, step=None):
    """Tamanho de cada item direto de `path`. -> [(nome, caminho, tamanho, é_pasta)]
    Opcionais: `progress(pasta, arquivos, bytes)` a cada pasta lida (vem de várias threads ao mesmo tempo) e
    `step(prontos, total)` quando termina cada item direto de `path`."""
    items = []
    try:
        with os.scandir(path) as it:
            entries = list(it)
    except OSError:
        return items
    count = [0]
    lock = threading.Lock()
    if step is not None:
        step(0, len(entries))

    def measure_one(e):
        try:
            if e.is_symlink():
                return None
            st = e.stat(follow_symlinks=False)
            if e.is_dir(follow_symlinks=False):
                if st.st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT:
                    return None
                return (e.name, e.path, dir_size(e.path, cancel, progress), True)
            if progress is not None:
                progress(e.path, 1, st.st_size, False)
            return (e.name, e.path, st.st_size, False)
        except OSError:
            return None

    def one(e):
        r = measure_one(e)
        if step is not None:
            with lock:
                count[0] += 1
                n = count[0]
            step(n, len(entries))
        return r

    with ThreadPoolExecutor(max_workers=8) as ex:
        for r in ex.map(one, entries):
            if r:
                items.append(r)
    items.sort(key=lambda x: x[2], reverse=True)
    return items


def find_big_files(root, min_bytes, cancel=None, progress=None, top=100):
    heap = []  # (tamanho, caminho)
    seen = 0
    stack = [root]
    while stack:
        if cancel is not None and cancel.is_set():
            break
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        st = e.stat(follow_symlinks=False)
                        if e.is_dir(follow_symlinks=False):
                            if not st.st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT:
                                stack.append(e.path)
                        else:
                            seen += 1
                            if st.st_size >= min_bytes:
                                if len(heap) < top:
                                    heapq.heappush(heap, (st.st_size, e.path))
                                elif st.st_size > heap[0][0]:
                                    heapq.heapreplace(heap, (st.st_size, e.path))
                    except OSError:
                        pass
        except OSError:
            pass
        if progress and seen % 500 < 50:
            progress(seen, d)
    return sorted(heap, reverse=True)


def send_to_trash(path):
    from send2trash import send2trash
    send2trash(os.path.normpath(path))


# -------------------------------------------------------------------- limpeza
def _env(name):
    return os.environ.get(name, "")


def _expand(patterns):
    out = []
    for p in patterns:
        if not p:
            continue
        if any(ch in p for ch in "*?["):
            out.extend(glob.glob(p))
        elif os.path.exists(p):
            out.append(p)
    return out


def _browser_caches():
    local = _env("LOCALAPPDATA")
    roaming_roots = [
        os.path.join(local, r"Google\Chrome\User Data"),
        os.path.join(local, r"Microsoft\Edge\User Data"),
        os.path.join(local, r"BraveSoftware\Brave-Browser\User Data"),
        os.path.join(local, r"Vivaldi\User Data"),
        os.path.join(_env("APPDATA"), r"Opera Software\Opera Stable"),
    ]
    subs = ["Cache", "Code Cache", "GPUCache", r"Service Worker\CacheStorage"]
    pats = []
    for root in roaming_roots:
        for prof in ("Default", "Profile *"):
            for s in subs:
                pats.append(os.path.join(root, prof, s))
        pats.append(os.path.join(root, "ShaderCache"))
        pats.append(os.path.join(root, "GrShaderCache"))
    pats.append(os.path.join(local, r"Mozilla\Firefox\Profiles\*\cache2"))
    return _expand(pats)


def _steam_path():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            return os.path.normpath(winreg.QueryValueEx(k, "SteamPath")[0])
    except OSError:
        return ""


def _app_caches():
    ap, lo = _env("APPDATA"), _env("LOCALAPPDATA")
    pats = []
    if ap:
        for sub in (r"discord\Cache", r"discord\Code Cache", r"discord\GPUCache",
                    r"Code\Cache", r"Code\CachedData", r"Code\Code Cache", r"Code\GPUCache",
                    r"Code\CachedExtensionVSIXs",
                    r"Microsoft\Teams\Cache", r"Microsoft\Teams\Code Cache", r"Microsoft\Teams\GPUCache",
                    r"Microsoft\Teams\Service Worker\CacheStorage",
                    r"Adobe\Common\Media Cache Files", r"Adobe\Common\Media Cache"):
            pats.append(os.path.join(ap, sub))
    if lo:
        for sub in (r"Spotify\Data", r"Steam\htmlcache", "npm-cache", r"pip\Cache"):
            pats.append(os.path.join(lo, sub))
    steam = _steam_path()
    if steam:
        # steamapps\shadercache fica de fora: é o item "shaders", desmarcado (apagar faz o jogo engasgar recompilando)
        pats.append(os.path.join(steam, r"appcache\httpcache"))
    return _expand(pats)


def _steam_shaders():
    steam = _steam_path()
    return _expand([os.path.join(steam, r"steamapps\shadercache")]) if steam else []


@dataclass
class Cleaner:
    key: str
    name: str
    desc: str
    default: bool = True
    admin: bool = False
    special: str = ""        # "recycle" tem tratamento próprio
    getter: object = None    # função -> lista de caminhos
    warn: str = ""           # aviso mostrado antes de limpar (itens que mexem em algo do sistema)
    size: int = 0
    freed: int = 0

    def targets(self):
        return self.getter() if self.getter else []


def make_cleaners(old_bin=False):
    """old_bin: a Lixeira entra só com o que foi apagado há mais de BIN_DAYS dias (limpeza do Início)."""
    win = _env("SystemRoot") or r"C:\Windows"
    local = _env("LOCALAPPDATA")
    return [
        Cleaner("temp_user", "Arquivos temporários do usuário",
                "Sobras de programas na pasta Temp. Seguro.",
                getter=lambda: _expand([_env("TEMP")])),
        Cleaner("temp_win", "Arquivos temporários do Windows",
                "Pasta Windows\\Temp. Precisa de administrador.", admin=True,
                getter=lambda: _expand([os.path.join(win, "Temp")])),
        Cleaner("recycle", f"Lixeira, há mais de {BIN_DAYS} dias",
                f"O que você apagou há mais de {BIN_DAYS} dias.", special="recycle_old") if old_bin else
        Cleaner("recycle", "Lixeira",
                "Tudo que você já apagou e ainda está na lixeira.", special="recycle"),
        Cleaner("browsers", "Cache dos navegadores",
                "Chrome, Edge, Brave, Opera e Firefox. Feche os navegadores antes. Não apaga senhas nem histórico. "
                "Os sites ficam mais lentos na primeira visita depois, até o cache encher de novo.",
                default=False, getter=_browser_caches),
        Cleaner("appcache", "Cache de apps (Discord, Spotify, Steam, Teams, VS Code, Adobe)",
                "Só cache, não apaga contas nem músicas baixadas. Alguns apps podem pedir para entrar de novo. Feche antes.",
                default=False, getter=_app_caches),
        Cleaner("shaders", "Cache de shaders dos jogos (Steam)",
                "Shaders já compilados dos jogos da Steam. Depois de apagar, os jogos recompilam tudo e engasgam nas "
                "primeiras partidas. Só vale para liberar espaço de jogos que você já desinstalou.",
                default=False, getter=_steam_shaders),
        Cleaner("thumbs", "Miniaturas e ícones em cache",
                "O Windows recria sozinho, mas as pastas com fotos abrem mais devagar até isso acontecer.",
                default=False, getter=lambda: _expand([
                    os.path.join(local, r"Microsoft\Windows\Explorer\thumbcache_*.db"),
                    os.path.join(local, r"Microsoft\Windows\Explorer\iconcache_*.db"),
                ])),
        Cleaner("wu", "Downloads do Windows Update",
                "Instaladores de atualização já baixados. Precisa de administrador.", admin=True,
                getter=lambda: _expand([os.path.join(win, r"SoftwareDistribution\Download")])),
        Cleaner("do", "Cache de entrega do Windows (Delivery Optimization)",
                "Cache de atualizações compartilhadas. Precisa de administrador.", admin=True,
                getter=lambda: _expand([os.path.join(win, r"ServiceProfiles\NetworkService\AppData\Local\Microsoft\Windows\DeliveryOptimization\Cache")])),
        Cleaner("wer", "Relatórios de erro dos programas",
                "Arquivos de diagnóstico que o Windows guarda quando um programa trava.",
                getter=lambda: _expand([
                    os.path.join(local, r"Microsoft\Windows\WER"),
                    os.path.join(_env("ProgramData"), r"Microsoft\Windows\WER"),
                    os.path.join(local, "CrashDumps"),
                ])),
        Cleaner("bsod", "Dumps de tela azul",
                "MEMORY.DMP e minidumps: a única pista do que causou uma tela azul. Apague só se o PC está estável. "
                "Precisa de administrador.", default=False, admin=True,
                getter=lambda: _expand([
                    os.path.join(win, "Minidump"),
                    os.path.join(win, "MEMORY.DMP"),
                ])),
        Cleaner("logs", "Logs antigos do Windows",
                "Registros de instalação (CBS). Precisa de administrador.", default=False, admin=True,
                getter=lambda: _expand([os.path.join(win, r"Logs\CBS")])),
    ]


class _RBInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]


def recycle_size():
    info = _RBInfo()
    info.cbSize = ctypes.sizeof(_RBInfo)
    try:
        if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) == 0:
            return info.i64Size
    except Exception:
        pass
    return 0


BIN_DAYS = 30


def _bins():
    """A lixeira desta pessoa em cada disco (cada conta tem a sua pasta, com o SID)."""
    import win32api
    import win32security
    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), win32security.TOKEN_QUERY)
    sid = win32security.ConvertSidToStringSid(win32security.GetTokenInformation(token, win32security.TokenUser)[0])
    return [os.path.join(d.mountpoint, "$Recycle.Bin", sid) for d in psutil.disk_partitions()]


def _old_in_bin(days=BIN_DAYS):
    """-> [(conteúdo $R…, registro $I…, tamanho)] do que foi apagado há mais de `days` dias. O registro do Windows diz
    a data; sem conseguir ler, o item não entra."""
    out, limit = [], time.time() - days * 86400
    try:
        folders = _bins()
    except Exception:
        return out
    for folder in folders:
        try:
            names = [n for n in os.listdir(folder) if n[:2].upper() == "$I"]
        except OSError:
            continue                                 # disco sem lixeira
        for name in names:
            info, real = os.path.join(folder, name), os.path.join(folder, "$R" + name[2:])
            try:
                with open(info, "rb") as f:
                    kind, size, when = struct.unpack("<qqq", f.read(24))
            except (OSError, struct.error):
                continue
            if kind in (1, 2) and 0 < when / 10_000_000 - 11644473600 < limit and os.path.lexists(real):
                out.append((real, info, max(0, size)))
    return out


def _empty_old_bin():
    for real, info, _ in _old_in_bin():
        _wipe(real)
        if not os.path.lexists(real):                # preso por algum programa: o registro fica, para ainda dar para recuperar
            _wipe(info)
    try:
        ctypes.windll.shell32.SHUpdateRecycleBinIcon()
    except Exception:
        pass


def measure(c, cancel=None, progress=None, step=None):
    """Mede quanto o item de limpeza ocupa. Opcionais: `progress(pasta, arquivos, bytes)` a cada pasta lida e
    `step(prontos, total)` a cada caminho do item terminado (a Lixeira não tem nenhum dos dois)."""
    if c.special == "recycle":
        c.size = recycle_size()
    elif c.special == "recycle_old":
        c.size = sum(size for _, _, size in _old_in_bin())
    else:
        paths = c.targets()
        total = 0
        for k, p in enumerate(paths):
            total += path_size(p, cancel, progress)
            if os.path.isdir(p):                     # não promete o que a limpeza vai pular
                try:
                    total -= sum(path_size(e.path) for e in os.scandir(p) if e.name.startswith("_MEI") and _busy_mei(e.path))
                except OSError:
                    pass
            if step is not None:
                step(k + 1, len(paths))
        c.size = total
    return c.size


def low_priority():
    """Põe a thread atual em modo 'segundo plano' do Windows: pouca CPU, pouco disco, não atrapalha o PC."""
    try:
        ctypes.windll.kernel32.SetThreadPriority(ctypes.c_void_p(-2), 0x00010000)  # THREAD_MODE_BACKGROUND_BEGIN
    except Exception:
        pass


def quick_summary(progress=None):
    """Resumo rápido do PC, sem pedir administrador. `progress(dict)` recebe o que já foi calculado."""
    import startup
    low_priority()
    out = {}
    total, _, free = disk_usage("C:\\")
    out["free"], out["total"] = free, total
    if progress:
        progress(dict(out))
    try:
        out["startup"] = sum(1 for i in startup._list_run() + startup._list_folders() if i.enabled)
    except Exception:
        out["startup"] = 0
    if progress:
        progress(dict(out))
    out["junk"] = sum(measure(c) for c in make_cleaners(old_bin=True) if c.default and not c.admin)
    if progress:
        progress(dict(out))
    return out


def _stop_services(names):
    """Para os serviços que estão rodando e devolve quais eram."""
    lst = ",".join(f"'{n}'" for n in names)
    out = ps("$r=@(); foreach ($n in @(" + lst + ")) { $s = Get-Service $n -ErrorAction SilentlyContinue; "
             "if ($s -and $s.Status -eq 'Running') { $r += $n; Stop-Service $n -Force -ErrorAction SilentlyContinue } }; "
             "$r -join ','", timeout=90)
    return [n for n in out.strip().split(",") if n]


def _start_services(names):
    for n in names:
        ps(f"Start-Service -Name '{n}' -ErrorAction SilentlyContinue", timeout=60)


def _wipe(p):
    try:
        if os.path.isfile(p) or os.path.islink(p):
            os.chmod(p, 0o666)
            os.remove(p)
        elif os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
    except OSError:
        pass


def _busy_mei(d):
    """Pasta _MEI* (arquivos de um .exe do PyInstaller) que ainda pode estar em uso. Sobra de programa fechado à força: False."""
    if os.path.normcase(d) == os.path.normcase(getattr(sys, "_MEIPASS", "")):
        return True
    try:
        if time.time() - os.path.getmtime(d) < 3600:
            return True
        dlls = [e.path for e in os.scandir(d) if e.name.lower().endswith(".dll")]
        for p in dlls:
            with open(p, "r+b"):        # DLL carregada não abre para escrita; não escreve nada
                pass
    except OSError:
        return True
    return not dlls


def run_cleaner(c):
    before = measure(c)
    stopped = []
    if c.key == "wu":
        # o Windows Update trava os arquivos baixados: para os serviços, limpa e religa
        stopped = _stop_services(["wuauserv", "bits"])
    try:
        if c.special == "recycle":
            # SHERB_NOCONFIRMATION | NOPROGRESSUI | NOSOUND
            ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
        elif c.special == "recycle_old":
            _empty_old_bin()
        else:
            for p in c.targets():
                if os.path.isdir(p):
                    try:
                        with os.scandir(p) as it:
                            children = [e.path for e in it]
                    except OSError:
                        continue
                    for ch in children:
                        # pasta _MEI* = arquivos do próprio programa (e de outros .exe do PyInstaller) em uso
                        if os.path.basename(ch).startswith("_MEI") and _busy_mei(ch):
                            continue
                        _wipe(ch)
                else:
                    _wipe(p)
    finally:
        _start_services(stopped)
    after = measure(c)
    c.freed = max(0, before - after)
    return c.freed


# --------------------------------------------------------------------- extras
def hiberfil_size():
    try:
        return os.path.getsize(r"C:\hiberfil.sys")
    except OSError:
        return 0


def windows_old_size():
    p = r"C:\Windows.old"
    return dir_size(p) if os.path.isdir(p) else 0


def hibernate_off():
    r = subprocess.run(["powercfg", "/h", "off"], capture_output=True, creationflags=CREATE_NO_WINDOW)
    return r.returncode == 0


def component_cleanup():
    """Gera linhas de saída do DISM."""
    p = subprocess.Popen(
        ["Dism.exe", "/Online", "/Cleanup-Image", "/StartComponentCleanup"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW,
    )
    for raw in p.stdout:
        yield raw.decode("cp850", errors="replace").rstrip()
    p.wait()


def open_windows_cleanmgr():
    subprocess.Popen(["cleanmgr", "/d", "C"])


# ------------------------------------------------------------------- bloatware
# (trecho do nome em minúsculas, nome amigável, descrição, nível)
# nível: "lixo" = marcado por padrão | "opcional" = você decide
BLOAT_RULES = [
    ("candycrush", "Candy Crush", "Jogo patrocinado que vem instalado.", "lixo"),
    ("king.com", "Jogos da King", "Jogos patrocinados que vêm instalados.", "lixo"),
    ("bingnews", "Notícias (Bing)", "App de notícias da Microsoft.", "lixo"),
    ("bingweather", "Clima (Bing)", "App de clima da Microsoft.", "opcional"),
    ("bingfinance", "Finanças (Bing)", "App de finanças da Microsoft.", "lixo"),
    ("bingsports", "Esportes (Bing)", "App de esportes da Microsoft.", "lixo"),
    ("microsoft.news", "Notícias", "App de notícias da Microsoft.", "lixo"),
    ("getstarted", "Dicas", "Dicas do Windows.", "lixo"),
    ("gethelp", "Obter Ajuda", "Suporte da Microsoft.", "lixo"),
    ("officehub", "Office (hub)", "Atalho de propaganda do Office.", "lixo"),
    ("solitairecollection", "Microsoft Solitaire", "Pacote de jogos de paciência.", "lixo"),
    ("mixedreality", "Portal de Realidade Mista", "Só serve para óculos VR.", "lixo"),
    ("3dbuilder", "3D Builder", "Modelagem 3D que quase ninguém usa.", "lixo"),
    ("3dviewer", "Visualizador 3D", "Visualizador de modelos 3D.", "lixo"),
    ("print3d", "Print 3D", "Impressão 3D.", "lixo"),
    ("oneconnect", "Planos móveis", "Compra de plano de celular.", "lixo"),
    ("microsoft.people", "Pessoas", "Agenda de contatos da Microsoft.", "lixo"),
    ("skypeapp", "Skype", "Versão pré-instalada do Skype.", "lixo"),
    ("microsoft.wallet", "Carteira", "Carteira da Microsoft.", "lixo"),
    ("feedbackhub", "Central de Feedback", "Envia opiniões para a Microsoft.", "lixo"),
    ("windowsmaps", "Mapas", "Mapas offline do Windows.", "opcional"),
    ("zunemusic", "Groove Música", "Player de música antigo.", "lixo"),
    ("zunevideo", "Filmes e TV", "Player de vídeo/loja da Microsoft.", "lixo"),
    ("549981c3f5f10", "Cortana", "Assistente de voz da Microsoft.", "lixo"),
    ("powerautomate", "Power Automate", "Automação para empresas.", "lixo"),
    ("messaging", "Mensagens", "App de mensagens antigo.", "lixo"),
    ("networkspeedtest", "Teste de velocidade", "Teste de rede da Microsoft.", "lixo"),
    ("advertising", "Biblioteca de anúncios", "Usada para mostrar anúncios em apps.", "lixo"),
    ("msteams", "Microsoft Teams (pessoal)", "Chat pré-instalado.", "lixo"),
    ("microsoftteams", "Microsoft Teams (pessoal)", "Chat pré-instalado.", "lixo"),
    ("clipchamp", "Clipchamp", "Editor de vídeo da Microsoft.", "opcional"),
    ("yourphone", "Seu Telefone", "Liga o PC ao celular.", "opcional"),
    ("windowscommunicationsapps", "Email e Calendário", "Apps Email e Calendário do Windows.", "opcional"),
    ("stickynotes", "Notas Autoadesivas", "Post-its na tela.", "opcional"),
    ("todos", "Microsoft To Do", "Lista de tarefas.", "opcional"),
    ("office.onenote", "OneNote", "Anotações da Microsoft.", "opcional"),
    ("windowsalarms", "Alarmes e Relógio", "Alarmes e cronômetro.", "opcional"),
    ("soundrecorder", "Gravador de Voz", "Gravador de áudio.", "opcional"),
    ("windowscamera", "Câmera", "App da webcam. Mantenha se usa webcam.", "opcional"),
    ("windows.photos", "Fotos", "Visualizador de fotos padrão.", "opcional"),
    ("screensketch", "Recorte e Esboço", "Capturas de tela.", "opcional"),
    ("mspaint", "Paint 3D", "Paint novo (o Paint clássico continua).", "opcional"),
    ("gamingapp", "Xbox (app)", "App do Xbox/Game Pass.", "opcional"),
    ("xboxapp", "Xbox (app antigo)", "App antigo do Xbox.", "opcional"),
    ("xboxgamingoverlay", "Xbox Game Bar", "Barra de jogos (Win+G).", "opcional"),
    ("xboxgameoverlay", "Xbox Game Overlay", "Sobreposição do Xbox.", "opcional"),
    ("xboxspeechtotextoverlay", "Xbox fala-para-texto", "Recurso do Xbox.", "opcional"),
    ("xbox.tcui", "Xbox TCUI", "Interface do Xbox. Alguns jogos da Store usam.", "opcional"),
    ("xboxidentityprovider", "Xbox Identity", "Login Xbox. Alguns jogos da Store usam.", "opcional"),
    # terceiros patrocinados
    ("spotify", "Spotify", "Reinstale pelo site se usar.", "opcional"),
    ("twitter", "Twitter / X", "App patrocinado.", "lixo"),
    ("facebook", "Facebook", "App patrocinado.", "lixo"),
    ("instagram", "Instagram", "App patrocinado.", "lixo"),
    ("tiktok", "TikTok", "App patrocinado.", "lixo"),
    ("disney", "Disney+", "App patrocinado.", "lixo"),
    ("netflix", "Netflix", "App patrocinado.", "opcional"),
    ("primevideo", "Prime Video", "App patrocinado.", "opcional"),
    ("amazon", "Amazon", "App patrocinado.", "lixo"),
    ("linkedin", "LinkedIn", "App patrocinado.", "lixo"),
    ("flipboard", "Flipboard", "App patrocinado.", "lixo"),
    ("duolingo", "Duolingo", "App patrocinado.", "lixo"),
    ("hulu", "Hulu", "App patrocinado.", "lixo"),
    ("pandora", "Pandora", "App patrocinado.", "lixo"),
    ("shazam", "Shazam", "App patrocinado.", "lixo"),
    ("photoshopexpress", "Photoshop Express", "App patrocinado.", "lixo"),
    ("roblox", "Roblox", "Jogo patrocinado.", "opcional"),
    ("hiddencity", "Hidden City", "Jogo patrocinado.", "lixo"),
    ("magickingdoms", "Disney Magic Kingdoms", "Jogo patrocinado.", "lixo"),
    ("bubblewitch", "Bubble Witch", "Jogo patrocinado.", "lixo"),
    ("mcafee", "McAfee", "Antivírus de teste que vem instalado.", "lixo"),
    ("wildtangent", "WildTangent Games", "Jogos de teste.", "lixo"),
]

# Nunca aparecem na lista: sem eles o Windows ou o hardware quebra.
PROTECTED = (
    "windowsstore", "storepurchaseapp", "desktopappinstaller", "windowscalculator", "sechealthui",
    "vclibs", "net.native", "ui.xaml", "services.store", "extension", "codec",
    "microsoft.windows.", "microsoftwindows.", "windows.", "microsoft.aad", "accountscontrol",
    "lockapp", "win32webviewhost", "asynctextservice", "creddialoghost", "ecapp", "bioenrollment",
    "microsoftedge", "notepad", "windowsterminal", "intel", "nvidia", "realtek", "amd", "dolby",
    "waves", "synaptics", "elan", "dts", "microsoft.directx", "microsoft.winget", "webview2",
    "runtime", "languageexperience", "handwriting", "applicationcompat", "startexperiences",
    "onedrivesync", "shellex", "winapp",
)
# Apps "Microsoft.*" que não estão na lista de bloat são do sistema ou do próprio usuário: escondidos.
HIDE_PREFIX = ("microsoft.", "microsoftcorporation", "microsoftwindows")


@dataclass
class AppxItem:
    name: str
    full: str
    friendly: str
    desc: str
    level: str  # lixo | opcional | outro


def list_appx():
    script = (
        "Get-AppxPackage | Where-Object { -not $_.IsFramework -and -not $_.NonRemovable } | "
        "Select-Object Name,PackageFullName,@{n='Sig';e={\"$($_.SignatureKind)\"}} | ConvertTo-Json -Compress"
    )
    raw = ps(script, timeout=180).strip()
    if not raw:
        return []
    data = json.loads(raw)
    if isinstance(data, dict):
        data = [data]
    items = {}
    for d in data:
        name, full = d["Name"], d["PackageFullName"]
        if d.get("Sig") == "System":
            continue
        low = name.lower()
        rule = next((r for r in BLOAT_RULES if r[0] in low), None)
        if rule is None and (any(p in low for p in PROTECTED) or low.startswith(HIDE_PREFIX)):
            continue
        if rule is not None and any(p in low for p in ("windowscalculator", "storepurchase", "windowsstore")):
            continue
        if rule:
            item = AppxItem(name, full, rule[1], rule[2], rule[3])
        else:
            item = AppxItem(name, full, name, "App que não conheço. Só remova se souber o que é.", "outro")
        items[full] = item
    order = {"lixo": 0, "opcional": 1, "outro": 2}
    return sorted(items.values(), key=lambda i: (order[i.level], i.friendly.lower()))


def remove_appx(items, admin):
    """Gera linhas de progresso."""
    lines = []
    for it in items:
        n = it.name.replace("'", "''")
        f = it.full.replace("'", "''")
        lines.append(
            f"try {{ Remove-AppxPackage -Package '{f}' -ErrorAction Stop; Write-Output 'OK|{n}' }} "
            f"catch {{ Write-Output ('FAIL|{n}|' + $_.Exception.Message.Split([char]10)[0]) }}"
        )
        if admin:
            lines.append(
                f"try {{ Get-AppxProvisionedPackage -Online | Where-Object {{ $_.DisplayName -eq '{n}' }} | "
                f"Remove-AppxProvisionedPackage -Online -ErrorAction Stop | Out-Null }} catch {{}}"
            )
    yield from ps_stream("\n".join(lines))


# ------------------------------------------------------ programas instalados
SUSPECT = ("mcafee", "norton", "wildtangent", "toolbar", "livesafe", "driver booster", "pc optimizer",
           "wise care", "ccleaner pro", "ask.com", "yahoo", "babylon", "conduit", "opera gx browser promo",
           "candy", "booking.com", "hp support", "dell supportassist", "mcafee")


@dataclass
class Program:
    name: str
    publisher: str
    size: int
    uninstall: str
    location: str = ""
    suspect: bool = False
    regkey: tuple = ()          # (hive, caminho no registro): se a chave some, o programa foi mesmo desinstalado
    icon: str = ""              # DisplayIcon (costuma ser o .exe principal): lastuse.py acha a pasta por ele
    installed: str = ""         # InstallDate (AAAAMMDD), quando o instalador informa


def list_programs():
    roots = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    found = {}
    for hive, sub in roots:
        try:
            key = winreg.OpenKey(hive, sub)
        except OSError:
            continue
        for i in range(winreg.QueryInfoKey(key)[0]):
            try:
                sub_name = winreg.EnumKey(key, i)
                sk = winreg.OpenKey(key, sub_name)
            except OSError:
                continue

            def val(n, default=""):
                try:
                    return winreg.QueryValueEx(sk, n)[0]
                except OSError:
                    return default

            name = str(val("DisplayName")).strip()
            if not name or val("SystemComponent", 0) == 1 or val("ParentKeyName"):
                continue
            low = name.lower()
            if low.startswith(("update for", "security update", "hotfix", "microsoft visual c++", "microsoft .net",
                               "microsoft edge", "microsoft update health", "windows ")):
                continue
            uninst = val("QuietUninstallString") or val("UninstallString")
            if not uninst:
                continue
            uninst = str(val("UninstallString") or uninst)
            try:
                size = int(val("EstimatedSize", 0)) * 1024
            except (TypeError, ValueError):
                size = 0
            found[low] = Program(
                name, str(val("Publisher")), size, uninst, str(val("InstallLocation")),
                any(s in low for s in SUSPECT), (hive, sub + "\\" + sub_name),
                str(val("DisplayIcon")), str(val("InstallDate")),
            )
    return sorted(found.values(), key=lambda p: (not p.suspect, -p.size, p.name.lower()))


def regkey_exists(regkey):
    try:
        winreg.CloseKey(winreg.OpenKey(regkey[0], regkey[1]))
        return True
    except OSError:
        return False


def _split_command(cmd):
    """Separa 'exe' e 'argumentos' de uma linha de desinstalação (com ou sem aspas, com espaços no caminho)."""
    cmd = os.path.expandvars((cmd or "").strip())
    if cmd.startswith('"'):
        end = cmd.find('"', 1)
        return cmd[1:end], cmd[end + 1:].strip()
    m = re.search(r"\.(exe|bat|cmd|msc)\b", cmd, re.I)
    if m:
        return cmd[:m.end()], cmd[m.end():].strip()
    parts = cmd.split(" ", 1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def launch_uninstaller(cmd):
    """Abre o desinstalador e devolve o handle do processo (para esperar ele terminar), ou None se não abriu.
    Handle 0 = abriu, mas o Windows não deu o processo (acontece com alguns instaladores)."""
    from ctypes import wintypes

    class SEI(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                    ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                    ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    exe, args = _split_command(cmd)
    if os.path.isabs(exe) and not os.path.exists(exe):          # desinstalador apagado: nada de janela de erro do Windows
        return None
    ctypes.windll.ole32.CoInitialize(None)
    for verb in ("open", "runas"):
        info = SEI()
        info.cbSize = ctypes.sizeof(SEI)
        info.fMask = 0x40 | 0x100 | 0x8000          # NOCLOSEPROCESS | NOASYNC | NO_UI (o próprio instalador mostra os avisos)
        info.lpVerb, info.lpFile, info.lpParameters, info.nShow = verb, exe, args or None, 1
        if ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)):
            return info.hProcess or 0
    return None


def _descendants(pid):
    """Processos que descendem de `pid`, mesmo se `pid` já fechou (o instalador some e deixa um filho rodando)."""
    kids, found, todo = {}, set(), [pid]
    for p in psutil.process_iter(["pid", "ppid"]):
        kids.setdefault(p.info["ppid"], []).append(p.info["pid"])
    while todo:
        for c in kids.get(todo.pop(), []):
            if c not in found:
                found.add(c)
                todo.append(c)
    return found


def uninstall_and_wait(cmd, regkey, skip, cancel, max_wait=1800):
    """Abre o desinstalador e espera ele terminar de verdade.
    -> "removed" (sumiu da lista de programas), "kept" (terminou mas o programa continua), "skipped", "cancelled" ou "failed".
    `skip` e `cancel` são threading.Event: o usuário pula esta etapa ou para a fila inteira."""
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.WaitForSingleObject.argtypes, k.WaitForSingleObject.restype = [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD
    k.GetProcessId.argtypes, k.GetProcessId.restype = [wintypes.HANDLE], wintypes.DWORD
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    h = launch_uninstaller(cmd)
    if h is None:
        return "failed"
    pid = k.GetProcessId(h) if h else 0
    start, quiet = time.time(), 0
    try:
        while time.time() - start < max_wait:
            if cancel.is_set():
                return "cancelled"
            if skip.is_set():
                skip.clear()
                return "skipped"
            alive = (h and k.WaitForSingleObject(h, 0) == 0x102) or bool(pid and _descendants(pid))
            quiet = 0 if alive else quiet + 1
            gone = regkey and not regkey_exists(regkey)
            if (quiet >= 4 and gone) or quiet >= 14:          # 2 s sem nada rodando e o programa sumiu, ou 7 s sem nada rodando
                break
            time.sleep(0.5)
    finally:
        if h:
            k.CloseHandle(h)
    return "removed" if regkey and not regkey_exists(regkey) else "kept"


def run_uninstaller(cmd):
    """Abre o desinstalador pelo ShellExecute (funciona no .exe sem console e pede administrador se precisar)."""
    import ctypes
    exe, args = _split_command(cmd)
    if os.path.isabs(exe) and not os.path.exists(exe):
        return False
    shell = ctypes.windll.shell32.ShellExecuteW
    for verb in ("open", "runas"):
        if shell(None, verb, exe, args or None, None, 1) > 32:
            return True
    try:
        subprocess.Popen(cmd, shell=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


# ------------------------------------------------------------------ histórico
def _hist_file():
    base = paths.data_dir()
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "history.json")


def history_load():
    try:
        with open(_hist_file(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    return [h for h in data if isinstance(h, dict)] if isinstance(data, list) else []


def history_add(what, nbytes):
    if nbytes <= 0:
        return
    import time
    data = history_load()
    data.append({"t": time.strftime("%d/%m/%Y %H:%M"), "what": what, "bytes": int(nbytes)})
    try:
        with open(_hist_file(), "w", encoding="utf-8") as f:
            json.dump(data[-200:], f, ensure_ascii=False)
    except OSError:
        pass


def history_total():
    return sum(h.get("bytes", 0) for h in history_load())


# ---------------------------------------------------- ponto de restauração
_RESTORE_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\SystemRestore"
_RESTORE_TIME = 240


@contextlib.contextmanager
def _no_daily_limit():
    """Zera o limite do Windows de um ponto por dia só enquanto dura. Aqui, e não no script: quando o PowerShell passa do
    tempo ele é encerrado, e o valor antigo nunca voltaria."""
    name = "SystemRestorePointCreationFrequency"

    def put(value):
        with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _RESTORE_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if value is None:
                winreg.DeleteValue(k, name)
            else:
                winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, value)
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _RESTORE_KEY) as k:
            old = winreg.QueryValueEx(k, name)[0]
    except OSError:
        old = None
    put(0)
    try:
        yield
    finally:
        put(old)


def create_restore_point(desc="Faxina Várzea"):
    """-> (ok, mensagem). Precisa de administrador.
    O Windows só cria um ponto por dia (SystemRestorePointCreationFrequency, padrão 1440 min): sem isso o "ponto de antes"
    podia ser de ontem (ver _no_daily_limit)."""
    script = (
        "try { Enable-ComputerRestore -Drive 'C:\\' -ErrorAction SilentlyContinue; "
        f"Checkpoint-Computer -Description '{desc}' -RestorePointType MODIFY_SETTINGS "
        "-ErrorAction Stop -WarningVariable w -WarningAction SilentlyContinue; "
        "if ($w) { 'WARN|' + ($w -join ' ') } else { 'OK' } } catch { 'FAIL|' + $_.Exception.Message }"
    )
    try:
        with _no_daily_limit():
            out = ps(script, timeout=_RESTORE_TIME).strip()
    except subprocess.TimeoutExpired:
        return False, f"o Windows demorou mais de {_RESTORE_TIME // 60} minutos"
    if out == "OK":
        return True, "Ponto de restauração criado."
    if "1440" in out:
        return True, "Já existe um ponto de restauração de menos de 24h."
    return False, out.split("|", 1)[-1][:200] or "Não consegui criar."


# --------------------------------------------------------------- duplicados
_DUP_SKIP = ("\\windows\\", "\\program files", "\\programdata\\", "\\appdata\\", "$recycle.bin",
             "\\node_modules\\", "\\.git\\", "\\windowsapps\\", "\\steamapps\\", "system volume information")


def user_folders():
    home = os.path.expanduser("~")
    names = ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music")
    return [p for p in (os.path.join(home, n) for n in names) if os.path.isdir(p)]


def _hash_file(path, limit=None):
    import hashlib
    h = hashlib.blake2b(digest_size=16)
    with open(path, "rb") as f:
        if limit:
            h.update(f.read(limit))
        else:
            while True:
                chunk = f.read(1 << 20)
                if not chunk:
                    break
                h.update(chunk)
    return h.digest()


def find_duplicates(roots, min_bytes=1 << 20, cancel=None, progress=None):
    """-> [{'size': n, 'files': [(caminho, mtime), ...]}] ordenado pelo desperdício."""
    by_size = {}
    seen = 0
    stack = list(roots)
    while stack:
        if cancel is not None and cancel.is_set():
            return []
        d = stack.pop()
        if any(s in d.lower() + "\\" for s in _DUP_SKIP):
            continue
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        st = e.stat(follow_symlinks=False)
                        if e.is_dir(follow_symlinks=False):
                            if not st.st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT:
                                stack.append(e.path)
                        elif st.st_size >= min_bytes:
                            by_size.setdefault(st.st_size, []).append((e.path, st.st_mtime))
                            seen += 1
                    except OSError:
                        pass
        except OSError:
            pass
        if progress:
            progress(f"Listando arquivos… {seen} candidatos")

    groups = []
    cands = [(s, fs) for s, fs in by_size.items() if len(fs) > 1]
    for i, (size, files) in enumerate(cands):
        if cancel is not None and cancel.is_set():
            return []
        if progress and i % 5 == 0:
            progress(f"Comparando {i + 1}/{len(cands)}…")
        partial = {}
        for p, mt in files:
            try:
                partial.setdefault(_hash_file(p, 65536), []).append((p, mt))
            except OSError:
                pass
        for pg in partial.values():
            if len(pg) < 2:
                continue
            full = {}
            for p, mt in pg:
                try:
                    full.setdefault(_hash_file(p), []).append((p, mt))
                except OSError:
                    pass
            for fg in full.values():
                if len(fg) > 1:
                    groups.append({"size": size, "files": fg})
    groups.sort(key=lambda g: g["size"] * (len(g["files"]) - 1), reverse=True)
    return groups
