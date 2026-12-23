"""Modo game, perfis Normal e Agressivo: o que sai do caminho enquanto o jogo roda e volta depois.

  serviços   param (nunca são desativados) e são ligados de novo no fim do jogo. Precisa de administrador.
  apps       fecham; no fim o WebDark pergunta se reabre (ou reabre sozinho, se a pessoa escolheu).
  updaters   ficam só pausados e continuam no fim do jogo.

Regras: nada com som ou microfone, nada que está na tela, nada de antivírus, anti-cheat, áudio, rede ou vídeo (só entra
o que está nas listas abaixo). Tudo é gravado (gamemode.json, chave "quiet") antes de mexer.
"""
import ctypes
import os
import subprocess
import threading
import time
from ctypes import byref, wintypes

import psutil

SERVICES = {"updates": ("wuauserv", "bits", "DoSvc"), "indexer": ("WSearch", "SysMain"), "spooler": ("Spooler",)}

# chave do perfil -> (id, nome, .exe, como fechar, reabre no fim)
APPS = {
    "sync": (("onedrive", "OneDrive", ("onedrive.exe",), "onedrive", True),
             ("dropbox", "Dropbox", ("dropbox.exe",), "close", True)),
    "chat": (("teams", "Microsoft Teams", ("ms-teams.exe", "teams.exe"), "close", True),
             ("whatsapp", "WhatsApp", ("whatsapp.exe", "whatsapp.root.exe"), "close", True),
             ("telegram", "Telegram", ("telegram.exe",), "close", True),
             ("skype", "Skype", ("skype.exe",), "close", True),
             ("zoom", "Zoom", ("zoom.exe",), "close", True)),
    "phone": (("phonelink", "Vincular ao Celular", ("phoneexperiencehost.exe",), "close", False),
              ("widgets", "Widgets", ("widgets.exe", "widgetservice.exe"), "close", False)),
}

SUSPEND = {"updaters": ("googleupdate.exe", "googleupdater.exe", "microsoftedgeupdate.exe", "adobearm.exe", "jusched.exe")}

CLOSE_WAIT = 5.0             # depois do pedido de fechar, quanto espera antes de encerrar o que ficou na bandeja


# ------------------------------------------------------------------ escolha (funções puras)
def family(procs, mine):
    """PIDs do app e de tudo que ele abriu. A chamada do Teams e do WhatsApp sai num filho (msedgewebview2.exe)."""
    pids, more = {p["pid"] for p in mine}, True
    while more:
        kids = {p["pid"] for p in procs if p.get("ppid") in pids} - pids
        pids |= kids
        more = bool(kids)
    return pids


def pick_close(keys, procs, sound, shown):
    """procs: [{"pid", "name", ...}]. -> [(app, [procs])] dos apps marcados que dá para fechar agora.
    Um app inteiro fica de fora se qualquer processo dele tem som/microfone ou aparece na tela.
    sound None = não deu para ler o som: não fecha conversa (pode haver chamada)."""
    out = []
    for key, apps in APPS.items():
        if key not in keys or (sound is None and key == "chat"):
            continue
        for app in apps:
            mine = [p for p in procs if p["name"] in app[2]]
            if mine and not family(procs, mine) & (set(sound or ()) | set(shown)):
                out.append((app, mine))
    return out


def pick_suspend(keys, procs, sound, shown):
    names = {n for k, ns in SUSPEND.items() if k in keys for n in ns}
    return [p for p in procs if p["name"] in names and p["pid"] not in (sound or ()) and p["pid"] not in shown]


def root_of(mine):
    """O processo principal do app: aquele cujo pai não é do próprio app (é dele que se tira o caminho para reabrir)."""
    pids = {p["pid"] for p in mine}
    return next((p for p in mine if p.get("ppid") not in pids), mine[0])


# ------------------------------------------------------------------ controlador
class Quiet:
    """`save()` grava o registro antes e depois de cada mudança. `ops` é o Windows de verdade (trocado nos testes)."""

    def __init__(self, save, ops=None):
        self._save, self.ops = save, ops or WinOps()
        self.svc, self.susp, self.closed = [], {}, []      # serviços parados, {pid: ct} pausados, apps fechados
        self._lock = threading.RLock()

    def record(self):
        """Sem lock de propósito: é chamado por quem grava o gamemode.json, que já segura o lock dele."""
        svc, susp, closed = list(self.svc), dict(self.susp), list(self.closed)
        return {"svc": svc, "susp": {str(k): v for k, v in susp.items()}, "closed": closed} if svc or susp or closed else None

    def load(self, rec):
        """Soma ao que já tem: na abertura podem vir dois registros, o desta edição e o da outra (betaswap.records)."""
        rec = rec if isinstance(rec, dict) else {}
        self.svc += [s for s in rec.get("svc") or [] if isinstance(s, str) and s not in self.svc]
        self.susp.update({int(k): v for k, v in (rec.get("susp") or {}).items()})
        have = {a["id"] for a in self.closed}
        self.closed += [a for a in rec.get("closed") or [] if isinstance(a, dict) and a.get("id") and a["id"] not in have]

    # ---- serviços
    def stop_services(self, keys, stop=None):
        done = []
        for key, names in SERVICES.items():
            if key not in keys:
                continue
            for name in names:
                with self._lock:
                    if (stop is not None and stop.is_set()) or name in self.svc:
                        continue
                    try:
                        if name == "Spooler" and self.ops.print_jobs():      # imprimindo: deixa
                            continue
                        if not self.ops.can_stop(name):
                            continue
                        self.svc.append(name)
                        self._save()                                         # grava antes de parar
                        if self.ops.stop_service(name):
                            done.append(name)
                        else:
                            self.svc.remove(name)
                            self._save()
                    except Exception:
                        if name in self.svc:                                 # na dúvida fica no registro: ligar de novo não faz mal
                            done.append(name)
        return done

    # ---- updaters
    def suspend(self, keys, sound, shown, stop=None):
        n = 0
        for p in pick_suspend(keys, self.ops.procs(), sound, shown):
            with self._lock:
                if (stop is not None and stop.is_set()) or p["pid"] in self.susp:
                    continue
                self.susp[p["pid"]] = p["ct"]
                self._save()
                if self.ops.suspend(p["pid"], p["ct"]):
                    n += 1
                else:
                    self.susp.pop(p["pid"], None)
                    self._save()
        return n

    # ---- apps
    def close_apps(self, keys, sound, shown, stop=None):
        done = []
        for app, mine in pick_close(keys, self.ops.procs(), sound, shown):
            aid, label, _exes, how, again = app
            with self._lock:
                if stop is not None and stop.is_set():
                    break
                root = root_of(mine)
                entry = {"id": aid, "label": label, "path": root.get("exe") or "", "aumid": self.ops.aumid(root["pid"]),
                         "exes": list(app[2])}
                if again and not (entry["path"] or entry["aumid"]):
                    continue                                  # não saberia reabrir: não fecha
                new = again and not any(a["id"] == aid for a in self.closed)
                if new:
                    self.closed.append(entry)
                    self._save()                              # grava antes de fechar
                if self.ops.close(mine, how, entry["path"]):
                    done.append(label)
                elif new:
                    self.closed.remove(entry)
                    self._save()
        return done

    def close_one(self, exe, label):
        """Fecha um programa liberado no "otimizar ao abrir o jogo". Reabre sozinho no fim (entrada com "auto")."""
        mine = [p for p in self.ops.procs() if p["name"] == exe]
        if not mine:
            return False
        with self._lock:
            root = root_of(mine)
            entry = {"id": "auto:" + exe, "label": label, "path": root.get("exe") or "", "aumid": self.ops.aumid(root["pid"]),
                     "exes": [exe], "args": self.ops.args(root["pid"]), "auto": True}
            if not (entry["path"] or entry["aumid"]):
                return False                                  # não saberia reabrir: não fecha
            new = not any(a["id"] == entry["id"] for a in self.closed)
            if new:
                self.closed.append(entry)
                self._save()                                  # grava antes de fechar
            if self.ops.close(mine, "close", entry["path"]):
                return True
            if new:
                self.closed.remove(entry)
                self._save()
            return False

    def auto_ids(self):
        return {a["id"] for a in self.closed if a.get("auto")}

    def returned(self):
        """Dos fechados com "auto", os que você abriu de novo (têm janela). O que um serviço reergue escondido não conta."""
        shown = self.ops.visible()
        running = {p["name"] for p in self.ops.procs() if p["pid"] in shown}
        return [x for a in self.closed if a.get("auto") for x in a.get("exes") or () if x in running]

    def reopen_only(self, ids):
        """Reabre os de `ids` e mantém o resto da lista para a pergunta de sempre."""
        with self._lock:
            keep = [a for a in self.closed if a["id"] not in ids]
            self.closed = [a for a in self.closed if a["id"] in ids]
        done = self.reopen()
        with self._lock:
            self.closed = keep
            self._save()
        return done

    # ---- volta
    def restore(self):
        """Liga os serviços que parou e solta os updaters. O que não voltar fica no registro. True se desfez algo."""
        with self._lock:
            did = bool(self.svc or self.susp)
            for name in list(self.svc):
                try:
                    if self.ops.start_service(name):
                        self.svc.remove(name)
                except Exception:
                    pass
            for pid, ct in list(self.susp.items()):
                try:
                    self.ops.resume(pid, ct)
                except Exception:
                    pass
                self.susp.pop(pid, None)
            self._save()
            return did

    def pending(self):
        """O que ainda falta reabrir. Quem já está aberto (voltou sozinho no login do Windows) sai da lista."""
        with self._lock:
            if self.closed:
                running = {p["name"] for p in self.ops.procs()}
                left = [a for a in self.closed if not running & set(a.get("exes") or ())]
                if len(left) != len(self.closed):
                    self.closed = left
                    self._save()
            return [{"id": a["id"], "label": a["label"]} for a in self.closed]

    def reopen(self, ids=None):
        """Abre de novo os apps fechados (todos, ou só os de `ids`); os outros são esquecidos. -> nomes abertos"""
        with self._lock:
            entries, self.closed = self.closed, []
            self._save()
        running = {p["name"] for p in self.ops.procs()}
        done = []
        for a in entries:
            if (ids is not None and a["id"] not in ids) or running & set(a.get("exes") or ()):
                continue
            try:
                if self.ops.launch(a):
                    done.append(a["label"])
            except Exception:
                pass
        return done

    def forget(self):
        with self._lock:
            self.closed = []
            self._save()


# ------------------------------------------------------------------ Windows
class WinOps:
    def procs(self):
        """Processos da sessão atual (não mexe no que é de outro usuário logado)."""
        out, mine = [], _session(os.getpid())
        for p in psutil.process_iter(["name", "exe", "ppid", "create_time"]):
            i = p.info
            if _session(p.pid) != mine:
                continue
            out.append({"pid": p.pid, "name": (i["name"] or "").lower(), "exe": i["exe"] or "", "ppid": i["ppid"],
                        "ct": i["create_time"] or 0.0})
        return out

    def visible(self):
        """PIDs com janela visível."""
        import usage
        return usage._visible_pids()

    def args(self, pid):
        """Argumentos com que o programa foi aberto (ex.: --minimized), para reabrir do mesmo jeito."""
        try:
            return psutil.Process(pid).cmdline()[1:][:12]
        except psutil.Error:
            return []

    # ---- serviços (pywin32; só para/liga, nunca muda o tipo de início)
    def _service(self, name, access):
        import win32service as ws
        scm = ws.OpenSCManager(None, None, ws.SC_MANAGER_CONNECT)
        try:
            return ws, ws.OpenService(scm, name, access)
        finally:
            ws.CloseServiceHandle(scm)

    def can_stop(self, name):
        """Rodando, aceita parar e nenhum outro serviço ligado depende dele."""
        import win32service as ws
        try:
            ws, h = self._service(name, ws.SERVICE_QUERY_STATUS | ws.SERVICE_ENUMERATE_DEPENDENTS | ws.SERVICE_STOP)
        except Exception:
            return False                                # não existe, ou sem administrador
        try:
            st = ws.QueryServiceStatus(h)
            return (st[1] == ws.SERVICE_RUNNING and bool(st[2] & ws.SERVICE_ACCEPT_STOP)
                    and not ws.EnumDependentServices(h, ws.SERVICE_ACTIVE))
        finally:
            ws.CloseServiceHandle(h)

    def stop_service(self, name):
        import win32service as ws
        ws, h = self._service(name, ws.SERVICE_STOP | ws.SERVICE_QUERY_STATUS)
        try:
            ws.ControlService(h, ws.SERVICE_CONTROL_STOP)
            for _ in range(20):
                if ws.QueryServiceStatus(h)[1] == ws.SERVICE_STOPPED:
                    break
                time.sleep(0.25)
            return True                                 # pedido aceito: fica no registro até ligar de novo
        finally:
            ws.CloseServiceHandle(h)

    def start_service(self, name):
        """True se ficou ligado (ou se não há o que fazer: o serviço foi desativado por fora ou não existe)."""
        import win32service as ws
        try:
            ws, h = self._service(name, ws.SERVICE_START | ws.SERVICE_QUERY_STATUS)
        except Exception as e:
            return getattr(e, "winerror", None) == 1060          # não existe; sem acesso: tenta depois
        try:
            state = ws.QueryServiceStatus(h)[1]
            if state == ws.SERVICE_RUNNING:
                return True
            if state == ws.SERVICE_STOP_PENDING:
                return False
            ws.StartService(h, None)
            return True
        except Exception as e:
            return getattr(e, "winerror", None) in (1056, 1058)  # já rodando / desativado
        finally:
            ws.CloseServiceHandle(h)

    def print_jobs(self):
        """Há algo na fila de impressão? Se não der para ler, responde que sim (não para o spooler)."""
        try:
            import win32print
            for pr in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS, None, 1):
                h = win32print.OpenPrinter(pr[2])
                try:
                    if win32print.EnumJobs(h, 0, 1, 1):
                        return True
                finally:
                    win32print.ClosePrinter(h)
            return False
        except Exception:
            return True

    # ---- processos
    def suspend(self, pid, ct):
        try:
            p = psutil.Process(pid)
            if abs(p.create_time() - ct) > 1:
                return False
            p.suspend()
            return True
        except psutil.Error:
            return False

    def resume(self, pid, ct):
        try:
            p = psutil.Process(pid)
            if abs(p.create_time() - ct) <= 1:
                p.resume()
        except psutil.Error:
            pass

    def close(self, mine, how, path):
        """Pede para fechar; o que continuar (foi para a bandeja) é encerrado. O OneDrive sai pelo comando dele."""
        procs = []
        for p in mine:
            try:
                proc = psutil.Process(p["pid"])
                if abs(proc.create_time() - p["ct"]) <= 1:
                    procs.append(proc)
            except psutil.Error:
                pass
        if not procs:
            return False
        if how == "onedrive":
            if not path or not launch_user([path, "/shutdown"]):
                return False
            return not psutil.wait_procs(procs, timeout=CLOSE_WAIT * 2)[1]     # não saiu sozinho: deixa como está
        _post_close({p.pid for p in procs})
        try:
            _, alive = psutil.wait_procs(procs, timeout=CLOSE_WAIT)
            for proc in alive:
                try:
                    proc.terminate()
                except psutil.Error:
                    pass
            return not psutil.wait_procs(alive, timeout=2)[1]
        except psutil.Error:                      # de outro nível (administrador): o Windows não deixa nem esperar
            return False

    def aumid(self, pid):
        """Nome de app da Microsoft Store (reabre pela pasta de apps: o .exe em WindowsApps não abre direto)."""
        h = _k32.OpenProcess(0x1000, False, pid)
        if not h:
            return ""
        try:
            n = ctypes.c_uint32(512)
            buf = ctypes.create_unicode_buffer(n.value)
            return buf.value if _k32.GetApplicationUserModelId(h, byref(n), buf) == 0 else ""
        except (AttributeError, OSError):
            return ""
        finally:
            _k32.CloseHandle(h)

    def launch(self, a):
        if a.get("aumid"):
            explorer = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "explorer.exe")
            subprocess.Popen([explorer, "shell:AppsFolder\\" + a["aumid"]])
            return True
        path = a.get("path") or ""
        if not os.path.isfile(path):
            return False
        args = a.get("args") or {"onedrive": ["/background"], "telegram": ["-startintray"]}.get(a["id"], [])
        if launch_user([path] + args, minimized=True):
            return True
        # o token do Explorer não serviu (ex.: serviço "Logon secundário" desligado): o explorer.exe entrega o pedido
        # para o Explorer que já está aberto, então o app também abre sem administrador (sem os argumentos)
        explorer = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "explorer.exe")
        subprocess.Popen([explorer, path])
        return True


_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_u32 = ctypes.WinDLL("user32", use_last_error=True)
_adv = ctypes.WinDLL("advapi32", use_last_error=True)
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_u32.GetShellWindow.restype = wintypes.HWND
_u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u32.IsWindowVisible.argtypes = [wintypes.HWND]
_WNDPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def _session(pid):
    s = wintypes.DWORD()
    return s.value if _k32.ProcessIdToSessionId(pid, byref(s)) else -1


def _post_close(pids):
    def cb(hwnd, _):
        pid = wintypes.DWORD()
        _u32.GetWindowThreadProcessId(hwnd, byref(pid))
        if pid.value in pids and _u32.IsWindowVisible(hwnd):
            _u32.PostMessageW(hwnd, 0x0010, 0, 0)          # WM_CLOSE
        return True

    _u32.EnumWindows(_WNDPROC(cb), 0)


class _SI(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
                ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD), ("dwXSize", wintypes.DWORD),
                ("dwYSize", wintypes.DWORD), ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD),
                ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD), ("wShowWindow", wintypes.WORD),
                ("cbReserved2", wintypes.WORD), ("lpReserved2", ctypes.c_void_p), ("hStdInput", wintypes.HANDLE),
                ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE)]


class _PI(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE), ("dwProcessId", wintypes.DWORD),
                ("dwThreadId", wintypes.DWORD)]


def launch_user(cmd, minimized=False):
    """Abre um programa SEM administrador, mesmo com o WebDark elevado (usa a conta do Explorer). Um app aberto como
    administrador não aceita arrastar arquivo nem os atalhos dos outros."""
    si = _SI()
    si.cb = ctypes.sizeof(si)
    if minimized:
        si.dwFlags, si.wShowWindow = 1, 7                  # STARTF_USESHOWWINDOW, SW_SHOWMINNOACTIVE
    if not ctypes.windll.shell32.IsUserAnAdmin():
        import backend
        start = subprocess.STARTUPINFO()
        if minimized:
            start.dwFlags, start.wShowWindow = 1, 7
        subprocess.Popen(cmd, startupinfo=start, env=backend.fresh_start_env(), cwd=os.path.dirname(cmd[0]) or None,
                         close_fds=True)
        return True
    pid = wintypes.DWORD()
    _u32.GetWindowThreadProcessId(_u32.GetShellWindow(), byref(pid))
    proc = _k32.OpenProcess(0x1000, False, pid.value) if pid.value else None
    if not proc:
        return False                                       # sem Explorer: melhor não abrir do que abrir elevado
    tok, dup = wintypes.HANDLE(), wintypes.HANDLE()
    try:
        if not _adv.OpenProcessToken(wintypes.HANDLE(proc), 0x0002, byref(tok)):
            return False
        if not _adv.DuplicateTokenEx(tok, 0x018B, None, 2, 1, byref(dup)):
            return False
        pi = _PI()
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline(cmd))
        if not _adv.CreateProcessWithTokenW(dup, 0, None, line, 0, None, os.path.dirname(cmd[0]) or None, byref(si), byref(pi)):
            return False
        _k32.CloseHandle(pi.hProcess)
        _k32.CloseHandle(pi.hThread)
        return True
    finally:
        for h in (dup, tok):
            if h:
                _k32.CloseHandle(h)
        _k32.CloseHandle(proc)
