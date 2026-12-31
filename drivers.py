"""Aba Drivers (Limpeza): acha pacotes de driver antigos e instaladores que sobraram. Nada é apagado sozinho: só o que
o usuário marcar e confirmar.

Três tipos:
- "driver": pacote antigo no repositório do Windows (há um mais novo do mesmo .inf). Listar pede administrador.
- "folder": pasta onde o instalador da NVIDIA, AMD ou HP se desempacotou. Só as pastas fixas de FOLDERS.
- "file": instalador de driver esquecido em Downloads.
"""
import json
import os
import re
import shutil
import subprocess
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
        items.sort(key=lambda r: (r.get("date") or "", _version(r.get("version"))), reverse=True)
        newest = items[0]
        out += [dict(r, newest=newest.get("version", "")) for r in items[1:] if re.fullmatch(r"oem\d+\.inf", r["inf"], re.I)]
    return out


def is_installer(name, size):
    return (size >= MIN_FILE and name.lower().endswith(EXTENSIONS) and bool(INSTALLER.search(name))
            and not NOT_DRIVER.search(name))


def _size(path):
    return bk.dir_size(path) if os.path.isdir(path) else 0


def _packages(progress):
    progress("list")
    raw = bk.ps(_SCRIPT, timeout=180).strip()
    try:
        data = json.loads(raw) if raw else []
    except ValueError:
        return []
    out = []
    old = old_packages(data if isinstance(data, list) else [data])
    for n, r in enumerate(old):
        progress("size", n, len(old), os.path.basename(r["file"]))
        folder = os.path.dirname(r["file"])
        out.append({"kind": "driver", "name": f"{r.get('maker') or 'Driver'} · {os.path.basename(r['file'])}",
                    "detail": f"Versão {r.get('version')} de {r.get('date')}. A mais nova é a {r['newest']}. Pacote {r['inf']}.",
                    "size": _size(folder), "path": folder, "inf": r["inf"]})
    return out


def _folders(progress):
    out = []
    for n, (raw, what) in enumerate(FOLDERS):
        path = os.path.expandvars(raw)
        progress("folders", n, len(FOLDERS), path)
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


def scan(progress=lambda stage, done=0, total=0, name="": None):
    """progress(etapa, feitos, total, nome): etapas "list", "size", "folders" e "files".
    -> {"items": [...], "admin": bool}. Sem administrador os pacotes do Windows ficam de fora."""
    admin = bk.is_admin()
    items = (_packages(progress) if admin else []) + _folders(progress)
    progress("files")
    items += _files()
    items.sort(key=lambda i: i["size"], reverse=True)
    return {"items": [dict(i, id=n) for n, i in enumerate(items)], "admin": admin}


def delete(item):
    """Apaga um item que scan() devolveu, a pedido do usuário. -> (ok, mensagem de erro)."""
    if item["kind"] == "driver":                      # sem /force: se algum aparelho usa o pacote, o Windows recusa
        r = subprocess.run(["pnputil", "/delete-driver", item["inf"]], capture_output=True, timeout=120,
                           creationflags=bk.CREATE_NO_WINDOW)
        return (True, "") if r.returncode == 0 else (False, "o Windows ainda usa este pacote")
    try:
        if item["kind"] == "folder":
            allowed = {os.path.expandvars(p) for p, _ in FOLDERS}
            if item["path"] not in allowed or os.path.islink(item["path"]):
                return False, "pasta fora da lista"
            shutil.rmtree(item["path"])
        else:
            bk.send_to_trash(item["path"])
    except OSError as e:
        return False, e.strerror or str(e)
    return True, ""
