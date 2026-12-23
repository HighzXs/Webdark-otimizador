"""O WebDark instalado em pasta: um WebDark.exe pequeno e, ao lado, `app-<versão>` com todo o resto.

O .exe único (o que se baixa) se descompacta em %TEMP% a cada abertura, e ali qualquer programa da pessoa escreve. Como o
instalado abre no login como administrador, ele não pode passar por lá: roda direto de Arquivos de Programas.

Cada versão tem a sua pasta e o .exe sabe o nome da dele. Atualizar é gravar a pasta nova ao lado, com o programa aberto, e
só no fim trocar o .exe pequeno: se algo falhar no meio, continua valendo o par antigo, inteiro.
"""
import contextlib
import os
import re
import shutil
import sys
import zipfile
import zlib

from jsonfile import patient
from version import VERSION

FOLDER = f"app-{VERSION}"                  # também é o contents_directory do WebDark.spec
INNER_EXE = "instalado/WebDark.exe"        # dentro do .exe único: o .exe pequeno, que vai para a pasta
ZIP = "WebDark.zip"
_EXE = "WebDark.exe"
_FOLDER = re.compile(r"app-[\w.\-]+")


def _same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def in_folder():
    """Este WebDark roda em pasta (instalado), e não do .exe único?"""
    mei = getattr(sys, "_MEIPASS", "")
    return bool(getattr(sys, "frozen", False) and mei) and _same(os.path.dirname(mei), os.path.dirname(sys.executable))


def _crc(path):
    crc = 0
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            crc = zlib.crc32(chunk, crc)
    return crc


def _write(source, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + ".tmp"
    with open(tmp, "wb") as f:             # arquivo novo, sem copiar permissões: herda as da pasta
        shutil.copyfileobj(source, f, 1 << 20)
    patient(lambda: os.replace(tmp, dest))


@contextlib.contextmanager
def _undo(folder):
    """Se der errado, some com a pasta da versão nova (a que já existia fica: pode ser a que está aberta)."""
    existed = os.path.isdir(folder)
    try:
        yield
    except BaseException:
        if not existed:
            shutil.rmtree(folder, ignore_errors=True)
        raise


def install_files(home):
    """No .exe único: grava a pasta desta versão em `home`. -> caminho do .exe pequeno, para pôr no lugar por último."""
    base = sys._MEIPASS
    inner = os.path.join(base, *INNER_EXE.split("/"))
    if not os.path.isfile(inner):
        raise FileNotFoundError("Este WebDark.exe veio sem a versão para instalar.")
    dest = os.path.join(home, FOLDER)
    with _undo(dest):
        for folder, _, files in os.walk(base):
            for name in files:
                path = os.path.join(folder, name)
                if path == inner:
                    continue
                to = os.path.join(dest, os.path.relpath(path, base))
                if os.path.isfile(to) and os.path.getsize(to) == os.path.getsize(path) and _crc(to) == _crc(path):
                    continue               # já instalada nesta versão, talvez aberta: DLL em uso não aceita escrita
                with open(path, "rb") as f:
                    _write(f, to)
    return inner


def _check_names(names):
    """Só WebDark.exe e uma pasta app-…; nada que escreva fora daí. -> nome da pasta"""
    folders = set()
    for name in names:
        parts = name.split("/")
        if name == _EXE:
            continue
        if ("\\" in name or ":" in name or len(parts) < 2 or any(p in ("", ".", "..") for p in parts)
                or not _FOLDER.fullmatch(parts[0])):
            raise ValueError("A atualização tem um arquivo fora do lugar. Não vou instalar.")
        folders.add(parts[0])
    if _EXE not in names or len(folders) != 1:
        raise ValueError("A atualização veio incompleta. Não vou instalar.")
    return folders.pop()


def valid_zip(path):
    try:
        with zipfile.ZipFile(path) as z:
            _check_names([i.filename for i in z.infolist() if not i.is_dir()])
        return True
    except (OSError, ValueError, zipfile.BadZipFile):
        return False


def unpack(path, home, exe_name, valid_exe=lambda path: True):
    """Grava em `home` a pasta da versão que está no .zip e o .exe pequeno com o nome `exe_name` (quem chamou troca)."""
    try:
        with zipfile.ZipFile(path) as z:
            items = [i for i in z.infolist() if not i.is_dir()]
            with _undo(os.path.join(home, _check_names([i.filename for i in items]))):
                for i in items:
                    to = os.path.join(home, exe_name if i.filename == _EXE else i.filename.replace("/", os.sep))
                    if os.path.isfile(to) and os.path.getsize(to) == i.file_size and _crc(to) == i.CRC:
                        continue           # reinstalar a mesma versão com ela aberta: DLL em uso não aceita escrita
                    with z.open(i) as f:
                        _write(f, to)
                if not valid_exe(os.path.join(home, exe_name)):
                    raise ValueError("O programa da atualização não é válido. Não vou instalar.")
    except zipfile.BadZipFile as e:
        raise ValueError("O arquivo da atualização está estragado. Não vou instalar.") from e


def clean(home):
    """Na cópia instalada, depois de abrir: apaga as pastas de outras versões (a anterior, ou a de uma troca que falhou)."""
    if not in_folder() or not _same(os.path.dirname(sys.executable), home):
        return
    mine = os.path.basename(sys._MEIPASS).lower()
    for name in os.listdir(home):
        if _FOLDER.fullmatch(name) and name.lower() != mine:
            shutil.rmtree(os.path.join(home, name), ignore_errors=True)
