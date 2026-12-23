"""Atualização pelo GitHub Releases: procura versão nova, baixa o .exe e troca o arquivo."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlparse

import pacote
from version import REPO, VERSION

API = f"https://api.github.com/repos/{REPO}/releases/latest"
_HOSTS = ("github.com", "githubusercontent.com")
_HEADERS = {"User-Agent": "FaxinaVarzea-updater", "Accept": "application/vnd.github+json"}


@dataclass
class Update:
    version: str
    notes: str
    url: str
    size: int
    sha256: str


def _ver(text):
    return tuple(int(n) for n in re.findall(r"\d+", text)[:4]) or (0,)


def _trusted(url):
    p = urlparse(url)
    return p.scheme == "https" and any(p.hostname == h or p.hostname.endswith("." + h) for h in _HOSTS)


def check(repo=REPO, current=VERSION, name=""):
    """-> Update se existir versão mais nova, senão None. Erros de rede viram None.
    Sem argumentos: o WebDark; o instalado em pasta pega o .zip e o .exe único pega o .exe (ver pacote.py). `repo`/`current`/`name` servem para a Lumina (dock.maintain)."""
    try:
        req = urllib.request.Request(API if repo == REPO else f"https://api.github.com/repos/{repo}/releases/latest",
                                     headers=_HEADERS)
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.load(r)
    except (urllib.error.URLError, OSError, ValueError):
        return None
    tag = str(data.get("tag_name", ""))
    if _ver(tag) <= _ver(current):
        return None
    mine = repo == REPO and not name
    if mine and pacote.in_folder():
        name = pacote.ZIP.lower()
    for a in data.get("assets", []):
        url = a.get("browser_download_url", "")
        got = a.get("name", "").lower()
        if (got == name if name else got.endswith(".exe")) and _trusted(url):
            digest = str(a.get("digest") or "").lower().removeprefix("sha256:")
            return Update(tag.lstrip("vV"), str(data.get("body") or ""), url, int(a.get("size") or 0), digest)
    # lançamento sem o arquivo desta cópia: avisa da versão; sem SHA-256 a tela oferece a página de download
    return Update(tag.lstrip("vV"), str(data.get("body") or ""), "", 0, "") if mine else None


_LOAD = {"t": 0.0, "lvl": 0}


def load():
    """Quanto o PC está ocupado agora: 0 tranquilo, 1 médio, 2 pesado (CPU ou RAM quase no limite)."""
    import psutil
    now = time.monotonic()
    if now - _LOAD["t"] >= 2.0:                     # mede no máximo a cada 2 s (cpu_percent sem esperar)
        cpu, ram = psutil.cpu_percent(None), psutil.virtual_memory().percent
        _LOAD.update(t=now, lvl=2 if cpu >= 70 or ram >= 92 else 1 if cpu >= 40 or ram >= 85 else 0)
    return _LOAD["lvl"]


def pace():
    """Para a atualização automática: depois de cada pedaço baixado, espera mais quanto mais ocupado o PC está.
    Pesado: ~130 KB/s (o .exe leva uns 10 min). Médio: ~600 KB/s. Tranquilo: sem freio."""
    time.sleep((0, 0.1, 0.5)[load()])


def download(up, progress=None, pace=None):
    """Baixa o .exe novo para a pasta temporária e confere SHA-256 (obrigatório) e cabeçalho PE. -> caminho
    `pace()` (opcional) roda depois de cada pedaço de 64 KB: é o freio da atualização automática."""
    # Não usar tempfile.mkdtemp: no Python 3.13+ ele cria a pasta só para SISTEMA/Administradores/dono. O .exe
    # herdava essa permissão e, baixado pelo app como administrador, o Explorer sem admin não abria mais
    # ("O Windows não pode acessar o dispositivo, caminho ou arquivo especificado").
    folder = os.path.join(tempfile.gettempdir(), f"WebDark-update-{os.getpid()}-{int(time.time())}")
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, "FaxinaVarzea.exe.novo")
    h = hashlib.sha256()
    req = urllib.request.Request(up.url, headers=_HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=30) as r, open(dest, "wb") as f:
            total = int(r.headers.get("Content-Length") or up.size or 0)
            got = 0
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                got += len(chunk)
                if progress and total:
                    progress(got / total)
                if pace:
                    pace()
    except BaseException:
        discard(dest)                                # rede caiu no meio: não deixa pedaço no %TEMP%
        raise
    if not up.sha256:
        discard(dest)
        raise ValueError("O GitHub não informou o SHA-256 deste arquivo. Baixe pela página de versões.")
    if h.hexdigest() != up.sha256:
        discard(dest)
        raise ValueError("O arquivo baixado não bate com o SHA-256 do GitHub. Não vou instalar.")
    if not (pacote.valid_zip(dest) if urlparse(up.url).path.lower().endswith(".zip") else valid_exe(dest)):
        discard(dest)
        raise ValueError("O arquivo baixado não é um programa do Windows válido. Não vou instalar.")
    return dest


_MIN_EXE = 1_000_000


def valid_exe(path):
    """O arquivo parece um .exe do Windows de verdade? Tamanho mínimo, cabeçalho MZ e assinatura PE no lugar
    que o cabeçalho MZ aponta, marcado como executável (não DLL). Não prova que o programa funciona, mas barra
    lixo, página de erro HTML e download cortado no começo, que antes viravam o WebDark.exe."""
    try:
        size = os.path.getsize(path)
        if size < _MIN_EXE:
            return False
        with open(path, "rb") as f:
            mz = f.read(64)
            if len(mz) < 64 or mz[:2] != b"MZ":
                return False
            pe_at = int.from_bytes(mz[0x3C:0x40], "little")
            if pe_at < 64 or pe_at > size - 24:
                return False
            f.seek(pe_at)
            head = f.read(24)                        # "PE\0\0" + IMAGE_FILE_HEADER (20 bytes)
    except OSError:
        return False
    if len(head) < 24 or head[:4] != b"PE\0\0":
        return False
    machine = int.from_bytes(head[4:6], "little")
    chars = int.from_bytes(head[22:24], "little")
    return machine in (0x14C, 0x8664, 0xAA64) and bool(chars & 0x0002) and not chars & 0x2000   # EXECUTABLE_IMAGE, não DLL


def _rm(path):
    try:
        os.remove(path)
    except OSError:
        pass


def discard(path):
    """Apaga o .exe baixado e a pasta temporária dele (quando o apply falha ou o arquivo não serve)."""
    if not path:
        return
    _rm(path)
    try:
        os.rmdir(os.path.dirname(path))
    except OSError:
        pass


def can_self_update():
    return bool(getattr(sys, "frozen", False))


def can_write_exe_dir():
    """A pasta do .exe aceita escrita? Se não (ex.: Arquivos de Programas sem admin), nem adianta baixar."""
    folder = os.path.dirname(sys.executable)
    probe = os.path.join(folder, f".webdark-teste-{os.getpid()}")
    try:
        with open(probe, "wb") as f:
            f.write(b"0")
    except OSError:
        return False
    _rm(probe)
    return True


def cleanup():
    """Na abertura: apaga o WebDark.exe.new que uma troca falha deixou (ex.: arquivo estava bloqueado pelo antivírus
    quando o .bat tentou apagar) e pastas WebDark-update-* com mais de 1 dia no %TEMP%."""
    if can_self_update():
        _rm(sys.executable + ".new")
        _rm(sys.executable + ".zip.new")
        _rm(sys.executable + ".atualizar.bat")
    tmp = tempfile.gettempdir()
    try:
        names = os.listdir(tmp)
    except OSError:
        return
    old = time.time() - 86400
    for name in names:
        if not name.startswith("WebDark-update-"):
            continue
        folder = os.path.join(tmp, name)
        try:
            if os.path.getmtime(folder) > old:
                continue
            for f in os.listdir(folder):
                _rm(os.path.join(folder, f))
            os.rmdir(folder)
        except OSError:
            pass


def idle_seconds():
    """Há quantos segundos ninguém mexe no mouse nem no teclado (GetLastInputInfo). Jogo conta como uso."""
    import ctypes
    from ctypes import wintypes

    class _LII(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    li = _LII(ctypes.sizeof(_LII), 0)
    try:
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return 0.0
        now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
        return ((now - li.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return 0.0


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def apply(new_path, args="", restart=True, sha256=""):
    """Troca o .exe em uso pelo novo depois que este programa fechar e, com restart, abre de novo (com `args`).
    Quem chamou deve fechar o app. Levanta exceção (e não mexe em nada) se não conseguir preparar a troca.

    A troca é em dois passos para nunca deixar o .exe pela metade:
    1. Aqui, com o app ainda aberto: confere o SHA-256 de novo (o arquivo pode ter ficado horas na pasta temporária)
       e copia o novo para `WebDark.exe.new` NA PASTA DO .exe. copyfile não copia permissões: o arquivo herda as da
       pasta, como o .exe antigo (ver o bug de ACL de 2026-11-02).
    2. No .bat, depois que o app fecha: `move /y` do .new por cima do .exe. No mesmo disco isso é só renomear
       (atômico): se o Windows desligar no meio, fica o .exe velho inteiro, nunca um pedaço.
    Se a troca não der certo em ~40 s, o .bat apaga o .new e reabre o .exe antigo (com restart).

    Instalado em pasta, o arquivo é um .zip: ele é copiado para a pasta do programa, conferido ali e aberto; a pasta da
    versão nova fica ao lado da atual e o .bat troca só o .exe pequeno, do mesmo jeito.

    Sem SHA-256 não instala. O .new é conferido depois da cópia (SHA-256 e cabeçalho PE) e o .bat só faz o move se
    o .new ainda tiver o tamanho esperado; qualquer falha deixa o .exe antigo como está."""
    exe = sys.executable
    staged = exe + ".new"
    if not sha256:
        raise ValueError("Sem o SHA-256 do GitHub não dá para conferir a atualização. Não vou instalar.")
    if _sha256(new_path) != sha256:
        raise ValueError("O arquivo da atualização mudou depois do download. Não vou instalar.")
    folder = pacote.in_folder()
    if not folder and not valid_exe(new_path):
        raise ValueError("O arquivo da atualização não é um programa do Windows válido. Não vou instalar.")
    copy = exe + ".zip.new" if folder else staged
    try:
        shutil.copyfile(new_path, copy)
        if _sha256(copy) != sha256:                          # cópia cortada (disco cheio) ou mexida
            raise ValueError("A cópia da atualização saiu diferente. Não vou instalar.")
        if folder:
            pacote.unpack(copy, os.path.dirname(exe), os.path.basename(staged), valid_exe)
        elif not valid_exe(staged):
            raise ValueError("A cópia da atualização saiu diferente. Não vou instalar.")
    except (OSError, ValueError):
        _rm(staged)
        raise
    finally:
        if folder:
            _rm(copy)
    size = os.path.getsize(staged)
    again = (f'start "" "{exe}" {args}'.rstrip() + "\r\n") if restart else ""
    # na pasta do programa, e não na temporária: roda como administrador, e lá qualquer programa trocaria o script
    bat = exe + ".atualizar.bat"
    script = (
        "@echo off\r\n"
        "set n=0\r\n"
        ":retry\r\n"
        "set /a n+=1\r\n"
        "ping 127.0.0.1 -n 2 >nul\r\n"
        # o .new sumiu ou mudou de tamanho depois que o Python conferiu: não troca
        f'if not exist "{staged}" goto fail\r\n'
        f'for %%A in ("{staged}") do if not "%%~zA"=="{size}" goto fail\r\n'
        # move no mesmo disco = renomear (atômico). O .new já herdou as permissões da pasta do .exe
        f'move /y "{staged}" "{exe}" >nul 2>&1 && goto ok\r\n'
        "if %n% lss 40 goto retry\r\n"
        ":fail\r\n"                                     # não deu: fica o .exe antigo, inteiro
        "set d=0\r\n"
        ":delnew\r\n"                                   # o .new pode estar preso (antivírus): tenta por ~10 s
        "set /a d+=1\r\n"
        f'del /f "{staged}" >nul 2>&1\r\n'
        f'if exist "{staged}" if %d% lss 10 (ping 127.0.0.1 -n 2 >nul & goto delnew)\r\n'
        ":ok\r\n"
        f'del "{new_path}" >nul 2>&1\r\n'
        + again +                                            # reabre sempre (o novo, ou o antigo se a troca falhou)
        "ping 127.0.0.1 -n 9 >nul\r\n"                      # o app novo confere quem o abriu: este script não pode sumir antes
        # apaga a si mesmo e a pasta temporária (que fica vazia)
        f'(goto) 2>nul & del "%~f0" & rmdir "{os.path.dirname(new_path)}" >nul 2>&1\r\n'
    )
    with open(bat, "w", encoding="cp850", errors="replace") as f:
        f.write(script)
    from backend import fresh_start_env
    subprocess.Popen(["cmd", "/c", bat], creationflags=0x08000000, stdin=subprocess.DEVNULL, env=fresh_start_env(),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
