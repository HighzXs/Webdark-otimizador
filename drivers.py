"""Aba Drivers (Limpeza): acha pacotes de driver antigos e instaladores que sobraram. Só lê: não muda nada no PC.

Três tipos:
- "driver": pacote antigo no repositório do Windows (há um mais novo do mesmo .inf). Listar pede administrador.
- "folder": pasta onde o instalador da NVIDIA, AMD ou HP se desempacotou. Só as pastas fixas de FOLDERS.
- "file": instalador de driver esquecido em Downloads.
"""
import json
import os
import re
import time

import backend as bk
import system

FOLDERS = (
    (r"%SystemDrive%\NVIDIA\DisplayDriver", "Instalador da NVIDIA já descompactado"),
    (r"%SystemDrive%\AMD", "Instalador da AMD já descompactado"),
    (r"%ProgramData%\NVIDIA Corporation\Downloader", "Atualizações de driver que a NVIDIA baixou"),
    (r"%SystemDrive%\SWSetup", "Instaladores que vieram no PC (HP)"),
)
# nomes dos instaladores oficiais; exige extensão de instalador para não pegar documento nem foto
INSTALLER = re.compile(r"(\d{3}\.\d{2}-(desktop|notebook)-|whql|nvidia|geforce|adrenalin|amd-software|radeon|realtek|"
                       r"driver|intel.*(graphics|wifi|bluetooth|chipset)|gfx_win)", re.I)
EXTENSIONS = (".exe", ".msi", ".zip", ".cab")
NOT_DRIVER = re.compile(r"driver.?(booster|easy|max|genius|pack)", re.I)      # esses são programas, não drivers
MIN_FILE = 5 * 1024 * 1024

_SCRIPT = ("Get-WindowsDriver -Online | ForEach-Object { [pscustomobject]@{ inf=[string]$_.Driver; "
           "file=[string]$_.OriginalFileName; maker=[string]$_.ProviderName; cls=[string]$_.ClassName; "
           "date=$_.Date.ToString('yyyy-MM-dd'); version=[string]$_.Version } } | ConvertTo-Json -Compress")


def _version(text):
    return tuple(int(x) for x in re.findall(r"\d+", text or ""))


def old_packages(rows):
    """Pacotes que têm um mais novo do mesmo .inf original. rows: a saída de _SCRIPT."""
    groups = {}
    for r in rows:
        if r.get("inf") and r.get("file"):
            groups.setdefault((os.path.basename(r["file"]).lower(), r.get("cls", "")), []).append(r)
    out = []
    for items in groups.values():
        items.sort(key=lambda r: (r.get("date", ""), _version(r.get("version"))), reverse=True)
        newest = items[0]
        out += [dict(r, newest=newest.get("version", "")) for r in items[1:] if re.fullmatch(r"oem\d+\.inf", r["inf"], re.I)]
    return out


def is_installer(name, size):
    return (size >= MIN_FILE and name.lower().endswith(EXTENSIONS) and bool(INSTALLER.search(name))
            and not NOT_DRIVER.search(name))


def _size(path):
    return bk.dir_size(path) if os.path.isdir(path) else 0


def _packages():
    raw = bk.ps(_SCRIPT, timeout=180).strip()
    try:
        data = json.loads(raw) if raw else []
    except ValueError:
        return []
    out = []
    for r in old_packages(data if isinstance(data, list) else [data]):
        folder = os.path.dirname(r["file"])
        out.append({"kind": "driver", "name": f"{r.get('maker') or 'Driver'} · {os.path.basename(r['file'])}",
                    "detail": f"Versão {r.get('version')} de {r.get('date')}. A mais nova é a {r['newest']}. Pacote {r['inf']}.",
                    "size": _size(folder), "path": folder})
    return out


def _folders():
    out = []
    for raw, what in FOLDERS:
        path = os.path.expandvars(raw)
        size = 0 if os.path.islink(path) else _size(path)
        if size:
            out.append({"kind": "folder", "name": path, "detail": what + ". O driver instalado não depende dela.",
                        "size": size, "path": path})
    return out


def _files():
    base, out = system.downloads_dir(), []
    try:
        entries = list(os.scandir(base))
    except OSError:
        return []
    for e in entries:
        try:
            st = e.stat()
            if e.is_file() and is_installer(e.name, st.st_size):
                when = time.strftime("%d/%m/%Y", time.localtime(st.st_mtime))
                out.append({"kind": "file", "name": e.name, "detail": f"Instalador em Downloads, de {when}.",
                            "size": st.st_size, "path": e.path})
        except OSError:
            pass
    return out


def scan():
    """-> {"items": [...], "admin": bool}. Sem administrador os pacotes do Windows ficam de fora."""
    admin = bk.is_admin()
    items = (_packages() if admin else []) + _folders() + _files()
    items.sort(key=lambda i: i["size"], reverse=True)
    return {"items": items, "admin": admin}
