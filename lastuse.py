"""Quando cada programa instalado foi usado pela última vez (aba Apps > Sem uso). Só leitura, nada sai do PC.

O Windows não guarda isso num lugar só. Junta três pistas e fica com a mais recente:
  UserAssist   HKCU: o que você abriu pelo Iniciar, atalhos e Explorer (caminho completo e data). Não precisa de admin.
  Prefetch     C:\\Windows\\Prefetch: um arquivo por .exe que rodou, com a data da última vez. Só como administrador.
  last_focus   o histórico de uso do WebDark (usage.py), quando a observação está ligada.
E o que está aberto agora conta como usado hoje. Sem pista nenhuma, o programa aparece como "sem registro de uso".
"""
import codecs
import datetime
import os
import struct
import time
import winreg

import psutil

IDLE_DAYS = 60                       # a partir de quanto tempo sem uso o programa entra na lista
UA_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist"
_EPOCH = 116444736000000000          # FILETIME de 1970-01-01
# nomes de .exe que vários programas têm (instalador, atualizador, desinstalador): não dizem qual programa você usou
_GENERIC = ("unins", "uninst", "setup", "install", "update", "updater", "crash", "helper", "elevate", "launcher", "bootstrap",
            "maintenance", "repair", "vc_redist", "dxsetup", "notification", "service", "squirrel", "createdump")


# runtimes, drivers e ferramentas que outros programas usam por baixo: "sem uso" neles não quer dizer que sobram
_DEPENDENCY = ("runtime", "redistributable", "redist", "framework", "sdk", "driver", "npcap", "winpcap", "java", "python",
               "build tools", "ferramentas de build", "visual studio installer", "webview", "directx", "physx", "vulkan",
               "plugin", "codec", "openal", "microsoft office", "onedrive", "teams machine-wide", "windows ", "intel(r)", "amd ",
               "realtek", "nvidia", "kaspersky", "antivirus", "defender", "eset", "avast", "avg ", "bitdefender", "norton", "mcafee")


def is_dependency(name):
    n = (name or "").lower()
    return any(k in n for k in _DEPENDENCY)


def _known():
    env = os.environ.get
    sysroot = env("SystemRoot") or r"C:\Windows"
    return {"{6D809377-6AF0-444B-8957-A3773F02200E}": env("ProgramW6432") or env("ProgramFiles") or r"C:\Program Files",
            "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}": env("ProgramFiles(x86)") or r"C:\Program Files (x86)",
            "{F38BF404-1D43-42F2-9305-67DE0B28FC23}": sysroot,
            "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}": os.path.join(sysroot, "System32"),
            "{D65231B0-B2F1-4857-A4CE-A8E7C6EA7D27}": os.path.join(sysroot, "SysWOW64"),
            "{F1B32785-6FBA-4FCF-9D55-7B8E7F157091}": env("LOCALAPPDATA") or "",
            "{3EB685DB-65F9-4CF6-A03A-E3EF65729F3D}": env("APPDATA") or ""}


def userassist():
    """-> {caminho do .exe em minúsculas: última vez (epoch)}"""
    out, known = {}, _known()
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, UA_KEY)
    except OSError:
        return out
    with root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            try:
                k = winreg.OpenKey(root, winreg.EnumKey(root, i) + r"\Count")
            except OSError:
                continue
            with k:
                for j in range(winreg.QueryInfoKey(k)[1]):
                    try:
                        name, data, _t = winreg.EnumValue(k, j)
                    except OSError:
                        continue
                    if not isinstance(data, bytes) or len(data) < 68:
                        continue
                    path = codecs.decode(name, "rot13")
                    if not path.lower().endswith(".exe"):
                        continue
                    for guid, real in known.items():
                        if path.upper().startswith(guid) and real:
                            path = real + path[len(guid):]
                            break
                    ft = struct.unpack_from("<Q", data, 60)[0]
                    if ft > _EPOCH:
                        ts = (ft - _EPOCH) / 1e7
                        p = path.lower()
                        out[p] = max(out.get(p, 0.0), ts)
    return out


def prefetch():
    """-> ({nome do .exe: última vez (epoch)}, conseguiu ler?). A pasta só abre como administrador."""
    out = {}
    folder = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "Prefetch")
    try:
        with os.scandir(folder) as it:
            for e in it:
                n = e.name.lower()
                if not n.endswith(".pf") or "-" not in n:
                    continue
                exe = n.rsplit("-", 1)[0]
                try:
                    out[exe] = max(out.get(exe, 0.0), e.stat().st_mtime)
                except OSError:
                    pass
    except OSError:
        return out, False
    return out, True


def _icon_exe(icon):
    s = (icon or "").strip().strip('"')
    s = s.split(",")[0].strip().strip('"')
    return s if s.lower().endswith(".exe") else ""


def folder_of(prog):
    """Pasta do programa: InstallLocation, senão a pasta do .exe do ícone. Pastas do Windows não valem."""
    win = (os.environ.get("SystemRoot") or r"C:\Windows").lower()
    for cand in (prog.location, os.path.dirname(_icon_exe(prog.icon))):
        c = os.path.expandvars((cand or "").strip().strip('"')).rstrip("\\/")
        if c and len(c) > 3 and not c.lower().startswith(win) and os.path.isdir(c):
            return c
    return ""


def _exes(folder, depth=2, limit=400):
    """Nomes dos .exe na pasta (até 2 níveis), menos os genéricos."""
    names, stack = set(), [(folder, 0)]
    while stack and len(names) < limit:
        d, lvl = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    n = e.name.lower()
                    if e.is_file(follow_symlinks=False) and n.endswith(".exe"):
                        if not n.startswith(_GENERIC):
                            names.add(n)
                    elif lvl < depth and e.is_dir(follow_symlinks=False):
                        stack.append((e.path, lvl + 1))
        except OSError:
            continue
    return names


def _installed_ts(s):
    try:
        return time.mktime(datetime.datetime.strptime(str(s).strip()[:8], "%Y%m%d").timetuple())
    except ValueError:
        return 0.0


def scan(programs, last_focus=None, now=None):
    """-> {"items": [{"i", "last", "days", "installed_days"}], "prefetch": bool}
    i = posição em `programs`; last = última vez (epoch) ou None; days = dias sem uso (None se nunca vi)."""
    now = now or time.time()
    ua = userassist()
    pf, pf_ok = prefetch()
    lf = {k.lower(): v for k, v in (last_focus or {}).items()}
    running = []
    for p in psutil.process_iter(["exe"]):
        try:
            if p.info["exe"]:
                running.append(p.info["exe"].lower())
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    items = []
    for i, prog in enumerate(programs):
        if is_dependency(prog.name):
            continue
        folder = folder_of(prog)
        if not folder:
            continue                                  # sem pasta não dá pra saber nada (e muitas vezes é só um componente)
        fl = folder.lower() + "\\"
        best = 0.0
        if any(r.startswith(fl) for r in running):
            best = now
        else:
            for path, ts in ua.items():
                if path.startswith(fl) and not os.path.basename(path).startswith(_GENERIC):
                    best = max(best, ts)
            for exe in _exes(folder):
                best = max(best, pf.get(exe, 0.0), lf.get(exe, 0.0))
        inst = _installed_ts(prog.installed)
        items.append({"i": i, "last": best or None, "days": int((now - best) // 86400) if best else None,
                      "installed_days": int((now - inst) // 86400) if inst else None})
    return {"items": items, "prefetch": pf_ok}
