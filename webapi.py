"""Ponte entre a interface HTML e o resto do programa.

O JavaScript chama os métodos públicos desta classe (window.pywebview.api.<nome>). Tarefas longas rodam numa
thread e avisam o JavaScript com _emit(evento, dados), que chega em window.__emit(evento, dados).
Atributos e métodos com "_" no começo não ficam visíveis para o JavaScript.
"""
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import webbrowser
import winsound
from dataclasses import asdict

import psutil

import autopt
import travadas
import fila
import drivers
import limitacoes
import limite
import relatorio
import winclose
import betaswap
import gamequiet
import popup
import webview

import backend as bk
import bench
import diagnostico
import famous
import score
import undo
import cache
import recs
import boottime
import selflean
import regtweaks
import cpu
import bugreport
import dock
import gamecheck
import health
import hwcheck
import installer
import lastuse
import gamemode
import mem
import memwatch
import memtrim
import overlay
import risk
import settings
import startup
import netopt
import novidades
import system
import thermal
import tweaks
import tweakstore
import updater
import usage
from tray import Tray
from version import BETA, REPO, VERSION

TITLE = "WebDark Otimizador"

OVERLAY_HTML = """<!doctype html><meta charset="utf-8"><style>
html,body{margin:0;height:100%;overflow:hidden;user-select:none;font:700 15px 'Segoe UI',sans-serif;color:#fff}
#b{height:100%;display:flex;align-items:center;justify-content:center;padding:0 14px;background:#16a34a;white-space:nowrap}
</style><div id="b"></div><script>function setBox(t,c){var b=document.getElementById('b');b.textContent=t;b.style.background=c}</script>"""


class _Direct:
    """Faz de conta de 'janela principal' para a bandeja: executa direto, sem fila."""

    @staticmethod
    def post(fn):
        fn()


def icon_path():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "icon.png")


class Api:
    def __init__(self):
        self._window = None
        self._prefs = settings.load()
        self._cancels = {k: threading.Event() for k in ("dirs", "dups", "dl", "files")}
        self._found = {}          # caminho -> nível de risco do último escaneamento (só esses podem ir pra lixeira)
        self._asked = {}         # programa -> quando pedimos para ele fechar e ele ficou aberto
        self._appx, self._progs, self._starts, self._procs = {}, {}, {}, {}   # o que a última busca achou, por id
        self._cleaners, self._dups, self._tweaks = {}, {}, {}
        self._disk_kind, self._restore_done, self._specs = "", False, None
        self._hw = None                                       # última leitura de hardware/BIOS
        self._heavy = threading.Lock()                        # leituras pesadas (PowerShell, disco) uma por vez: a abertura não puxa tudo junto
        self._scan_last, self._scan_busy = None, False        # varredura dos ajustes de sistema: (quando, resultado) e se está rodando
        self._frame = None                                    # moldura própria da janela (attach)
        self._opt_running = False                             # "Otimizar tudo" rodando
        self._uq_busy, self._uq_skip, self._uq_cancel = False, threading.Event(), threading.Event()   # fila de desinstalação
        psutil.cpu_percent(interval=None)                     # a primeira leitura é sempre 0: descarta
        self._cpu_at, self._cpu_last = 0.0, 0.0
        # vigia de temperatura (desligado até o usuário ativar na aba Segurança)
        self._cfg = thermal.load_config()
        self._sensor = thermal.Sensor()
        self._guard = thermal.Guard(self._sensor, self._cfg)
        self._guard.recover()
        self._sec_open, self._quitting, self._blink = False, False, False
        self._overlay, self._ov_visible, self._ov_last = None, False, None
        self._tray, self._bg_stop, self._update = None, threading.Event(), None
        self._upd_path, self._upd_busy, self._upd_applied = None, False, False   # atualização automática (_auto_update)
        self._upd_lock = threading.Lock()                  # um apply por vez (saída, automático e botão)
        self._update_cleaned = False
        self._freezer = mem.Freezer()                         # descongela o que um fechamento à força deixou parado
        self._lean = selflean.SelfLean(self._emit)           # o WebDark em repouso enquanto você joga (Modo game)
        self._gm = gamemode.GameMode(self._freezer, lambda: self._prefs, lambda: settings.save(self._prefs), self._emit,
                                     self._lean, ask=self._ask_reopen)
        self._popup = popup.Popup()                          # "quer otimizar o PC?" quando o jogo abre
        self._gm.on_game = self._auto_game
        self._gm.on_returned = self._auto_returned
        self._usage = usage.Observer(self._gm.current_game,  # observa o uso do PC só se o usuário ligou (usage_on)
                                     thermal.QuickTemp(self._sensor).read)   # e a temperatura junto (CPU e GPU)
        if self._prefs.get("usage_on") is True:
            self._usage.start()
        threading.Thread(target=self._guard_loop, daemon=True).start()
        self._memwatch = memwatch.PressureWatch(self._gm.current_game,   # guarda apertos de RAM e programas que só crescem
                                                lambda: self._prefs.get("mem_free_auto") if bk.is_admin() else None)
        self._memwatch.start()
        self._travadas = travadas.Detector(self._gm.current_game, lambda: self._prefs.get("travadas_on", True) is True,
                                           thermal.QuickTemp(self._sensor).read, bk.is_admin)
        self._travadas.start()
        self._home = {}                                       # Início: o que já foi lido nesta abertura (peça -> (quando, valor))
        self._home_busy, self._home_lock = False, threading.Lock()
        self._home_close, self._home_start = set(), {}        # só dá para fechar/desligar o que a fila mostrou
        self._home_temp = thermal.QuickTemp(self._sensor)
        self._bench = bench.Runner(thermal.QuickTemp(self._sensor).read)
        self._score = score.Runner(thermal.QuickTemp(self._sensor).read)
        self._famous = famous.Runner(thermal.QuickTemp(self._sensor).read, self._heat_on)
        self._drivers = {}
        self._lim = limitacoes.Runner(thermal.QuickTemp(self._sensor).read)
        if bench.ARG in sys.argv and bk.is_admin():          # reaberto pela tarefa agendada: continua o teste
            self._bench.resume()

    # ------------------------------------------------------------------ voltar tudo
    def _testing(self):
        """Algum teste medindo agora? Enquanto isso nada mexe em ajuste nem começa outro."""
        return self._bench.running or self._famous.running or self._score.running or self._lim.running

    def undo_list(self):
        trial = famous.trial()
        names = [x["name"] for x in undo.pending()]
        if trial and trial["item"]["name"] not in names:
            names.append(trial["item"]["name"])
        return names

    def undo_all(self):
        if self._testing() or self._opt_running:
            return {"done": [], "failed": [], "busy": True}
        trial, stuck = famous.trial(), []
        if trial and not famous.revert()[0]:          # o ajuste em teste volta ao registro antes, senão religaria depois
            stuck.append(trial["item"]["name"])
        result = undo.run(bk.is_admin(), lambda p: self._emit("undo:progress", p))
        if trial and not stuck and trial["item"]["name"] not in result["done"] + result["failed"]:
            result["done"].append(trial["item"]["name"])
        result["failed"] += stuck
        self._scan_last = None
        return result

    # ------------------------------------------------------------------ o próprio app
    def app_state(self):
        return {"installed": installer.is_installed(), "frozen": installer.is_frozen(), "beta": BETA}

    def app_repair(self):
        if BETA or not installer.is_installed():
            return {"ok": False, "msg": "Só no WebDark instalado."}
        if not bk.is_admin() or not installer.is_installed_copy():        # a cópia antiga muda de pasta ao abrir com permissão
            return {"ok": False, "msg": "Feche o WebDark, abra de novo e aceite o aviso do Windows para reparar."}
        installer.register(desktop=True)
        installer.autostart_set(True)
        return {"ok": True, "msg": "Atalhos, registro e início com o Windows refeitos."}

    def app_reinstall(self):
        """Baixa o último lançamento de novo, mesmo sendo a mesma versão, e troca o .exe."""
        if BETA or not installer.is_installed():
            return {"ok": False, "msg": "Só no WebDark instalado."}
        up = updater.check(current="0")
        if up is None or not self._self_ok(up):
            return {"ok": False, "msg": "Não consegui falar com o GitHub agora."}
        try:
            self._apply_update(updater.download(up), up)
        except Exception as e:
            return {"ok": False, "msg": str(e)[:200]}
        threading.Timer(0.6, self.quit).start()
        return {"ok": True, "msg": "Baixado. O WebDark vai fechar e abrir de novo."}

    def app_uninstall(self):
        if BETA or not installer.is_installed():
            return {"ok": False, "msg": "Só no WebDark instalado."}
        subprocess.Popen([sys.executable, "--uninstall"], env=bk.fresh_start_env(), creationflags=bk.CREATE_NO_WINDOW,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        threading.Timer(0.6, self.quit).start()
        return {"ok": True, "msg": "Confirme na janela que vai abrir."}

    # ------------------------------------------------------------------ benchmarks conhecidos
    def _heat_on(self):
        """[(chave, nome)] dos ajustes que esquentam e estão ligados."""
        return [(t.key, t.name) for t in regtweaks.REG_TWEAKS
                if t.key in diagnostico.HEAT_TWEAKS and regtweaks.state(t) is True]

    def famous_state(self):
        return self._famous.state()

    def famous_install(self):
        self._famous.install()
        return {}

    def famous_start(self, stress):
        if self._cfg.enabled:                                 # o vigia baixa o clock e mudaria a pontuação
            return {"msg": "Desligue o vigia de temperatura (aba Temperatura) e comece de novo."}
        if self._testing():
            return {"msg": "Espere o outro teste terminar."}
        self._famous.start(stress)
        return {}

    def famous_try(self, key):
        if key not in diagnostico.HEAT_TWEAKS or not bk.is_admin():
            return {"msg": "Precisa de administrador."}
        if self._testing():
            return {"msg": "Espere o teste terminar."}
        ok, msg = famous.try_off(key)
        self._scan_last = None
        return {"ok": ok, "msg": msg}

    def famous_revert(self):
        if self._testing():
            return {"msg": "Espere o teste terminar."}
        ok, msg = famous.revert()
        self._scan_last = None
        return {"ok": ok, "msg": msg}

    def famous_cancel(self):
        self._famous.cancel()
        return {}

    # ------------------------------------------------------------------ nota do PC
    def score_start(self):
        if self._bench.running or self._famous.running or self._lim.running:
            return dict(self.score_state(), error="Espere o outro teste terminar.")
        self._score.start()
        return self.score_state()

    def score_finish(self):
        return self.score_state()                     # quem grava é o próprio teste, mesmo se a tela fechar

    def score_state(self):
        data = score.load()
        results = bench.load().get("results") or []

        def state_of(key):
            try:
                kind, t = bench._find(key)
                if kind == "reg":
                    return regtweaks.state(t)
                return system.tweak_state(t, system.service_states())
            except Exception:
                return None

        last = data.get("last") or {}
        return {"running": self._score.running, "now": self._score.now,
                "error": self._score.error or ("O benchmark dos ajustes está rodando." if self._bench.running else ""),
                "points": score.points(last), "parts": last, "renderer": data.get("renderer", ""),
                "best": data.get("best") or {}, "t": data.get("t", 0), "runs": data.get("runs", 0),
                "each": {k: round(1000 * v / score.REF[k]) for k, v in last.items() if k in score.REF},
                "percent": None if self._score.running or not last else score.percent(data, score.missing(results, state_of), bool(results))}

    # ------------------------------------------------------------------ benchmark
    def bench_state(self):
        return {**self._bench.state(), "admin": bk.is_admin()}

    def bench_plan(self):
        return self._bench.plan()

    def bench_start(self, reboots):
        if self._cfg.enabled:                                 # o vigia baixa o clock quando esquenta e estragaria a medição
            return dict(self.bench_state(), phase="error", error="Desligue o vigia de temperatura (aba Temperatura) e comece de novo.")
        if self._famous.running or self._score.running or self._lim.running:
            return dict(self.bench_state(), phase="error", error="Espere o outro teste terminar.")
        if bk.is_admin():
            self._bench.start(bool(reboots))
        return self.bench_state()

    def bench_resume(self):
        if bk.is_admin():
            self._bench.resume()
        return self.bench_state()

    def bench_cancel(self):
        if bk.is_admin():
            self._bench.cancel()
        self._scan_last = None
        return self.bench_state()

    # ------------------------------------------------------------------ infra
    def _emit(self, event, payload=None):
        if self._window is None:
            return
        if self._lean.held(event, payload):                 # página suspensa durante o jogo: entrega quando ela voltar
            return
        try:
            self._window.evaluate_js(f"window.__emit({json.dumps(event)},{json.dumps(payload)})")
        except Exception:
            pass

    def _throttled(self, event, gap=0.25):
        """Devolve uma função que só avisa a tela a cada `gap` segundos (senão a janela engasga com milhares de avisos)."""
        last = [0.0]

        def emit(payload):
            now = time.monotonic()
            if now - last[0] >= gap:
                last[0] = now
                self._emit(event, payload)

        return emit

    def _thread(self, fn, done=None):
        """Roda fn numa thread. done=(evento, dados): se fn falhar, manda também esse evento de fim,
        senão a tela que espera por ele fica presa em "Procurando…" (e a barra de atividade não para)."""
        def run():
            try:
                fn()
            except Exception as e:
                bugreport.log(traceback.format_exc())
                self._emit("error", str(e))
                if done:
                    try:
                        self._emit(done[0], done[1])
                    except Exception:
                        pass

        threading.Thread(target=run, daemon=True).start()

    # ------------------------------------------------------------------ relatório de bug
    def bug_report(self):
        """Junta os logs num .zip na Área de Trabalho e mostra o arquivo. Nada é enviado."""
        try:
            path = bugreport.build()
            bugreport.reveal(path)
        except Exception as e:
            bugreport.log(traceback.format_exc())
            return {"ok": False, "msg": f"Não consegui criar o relatório: {e}"}
        return {"ok": True, "name": os.path.basename(path)}

    def bug_discord(self):
        webbrowser.open(bugreport.DISCORD)
        return True

    def bug_jslog(self, text):
        """Erro da tela (core.js), guardado para o relatório."""
        bugreport.log(f"tela: {text}")
        return True

    # ------------------------------------------------------------------ travadas
    def travadas_state(self):
        return {**self._travadas.report(), "on": self._prefs.get("travadas_on", True) is True, "admin": bk.is_admin()}

    def travadas_set(self, on):
        self._prefs["travadas_on"] = bool(on)
        settings.save(self._prefs)
        return self.travadas_state()

    def travadas_report(self, t):
        """Texto de um momento para a pessoa colar numa IA. Não envia nada."""
        event = self._travadas.find(t)
        return relatorio.build(event) if event else ""

    def travadas_clear(self):
        self._travadas.clear()
        return self.travadas_state()

    # ------------------------------------------------------------------ geral
    def info(self):
        news = novidades.pendente(self._prefs)
        if news is None:
            settings.save(self._prefs)                  # instalação nova: guarda que não há o que mostrar
        return {"name": TITLE, "version": VERSION + (" beta" if BETA else ""), "admin": bk.is_admin(), "drives": bk.fixed_drives(),
                "theme": self._prefs.get("theme", {}), "history_total": bk.history_total(),
                "pc": os.environ.get("COMPUTERNAME", ""), "news": news}

    # ------------------------------------------------------------------ Início: fila do que fazer (fila.py)
    _HOME_TTL = {"close": 45, "startup": 600, "junk": 600, "disks": 86400, "boot": 43200, "limit": 60}   # segundos
    _HOME_DISK = ("junk", "disks", "boot")                    # guardadas entre aberturas (cache.py)

    def _home_get(self, key):
        """(valor ou None, está velho?)"""
        item = self._home.get(key)
        if item is None and key in self._HOME_DISK:
            saved = cache.get("home_" + key)
            if isinstance(saved, dict) and saved.get("admin") == bk.is_admin():
                item = self._home[key] = (saved.get("t", 0), saved.get("v"))
        if item is None:
            return None, True
        return item[1], time.time() - item[0] > self._HOME_TTL[key]

    def _home_put(self, key, value):
        self._home[key] = (time.time(), value)
        if key in self._HOME_DISK:
            cache.put("home_" + key, {"t": time.time(), "admin": bk.is_admin(), "v": value})

    def _home_read_close(self):
        """Programas escondidos pesando (marcados) e, se a observação estiver ligada, os esquecidos (desmarcados:
        podem ter janela aberta com coisa não salva)."""
        never = self._prefs.get("rec_never") or []
        rows = [{"exe": r["exe"], "name": recs.nice(r["exe"]), "ram_mb": round(r["ram_mb"]), "checked": True}
                for r in usage.closable_now(self._gm.current_game, never)[:6]]
        if self._prefs.get("usage_on") is True:
            have = {r["exe"] for r in rows}
            rows += [{"exe": r["exe"], "name": r["name"], "ram_mb": r["ram_mb"], "checked": False}
                     for r in self.rec_state()["recs"]
                     if r["kind"] in ("heavy", "forgotten") and "close" in r["actions"] and r["running"] and r["exe"] not in have]
        return rows

    def _home_read_startup(self):
        admin = bk.is_admin()
        never = {x.lower() for x in self._prefs.get("rec_never") or []}
        unused = set()
        if self._prefs.get("usage_on") is True:
            unused = {r["exe"] for r in self.rec_state()["recs"] if r["kind"] == "startup"}
        out, found = [], {}
        for it in startup.list_startup_fast():
            exe = recs.exe_of_command(it.command)
            if (not it.enabled or (it.admin and not admin) or exe in never or it.advice == "keep"
                    or not (it.advice == "off" or exe in unused)):
                continue
            found[it.name] = it
            out.append({"key": it.name, "name": it.name, "note": it.note if it.advice == "off" else "você quase não usa", "checked": True})
        self._home_start = found
        return out

    def _home_read_junk(self):
        out, left = [], self._prefs.get("junk_left") or {}
        for c in self._quick_cleaners():
            if c.key in ("browsers", "appcache"):        # cache de navegador e de app: nunca no Início (faz relogar)
                continue
            size = bk.measure(c)
            if size < left.get(c.key, 0):                    # o que estava preso saiu: não esconder lixo novo
                left[c.key] = size
            n = size - left.get(c.key, 0)                     # o que a última limpeza não conseguiu apagar não volta
            if n > 0:
                out.append({"key": c.key, "name": c.name, "size": n, "checked": True})
        return out

    def _home_read_boot(self):
        r = boottime.read()
        if not r.get("ok") or not r.get("boots"):
            return {"s": None, "msg": "abra como administrador para medir" if not bk.is_admin() else "o Windows ainda não mediu"}
        slow = r["slow"][0]["name"] if r.get("slow") else ""
        return {"s": r["boots"][0]["total_s"], "slow": slow, "msg": ""}

    def _home_refresh(self, keys):
        readers = {"close": self._home_read_close, "startup": self._home_read_startup, "junk": self._home_read_junk,
                   "boot": self._home_read_boot, "limit": limite.read,
                   "disks": lambda: [{"name": d.name, "level": d.level, "headline": d.headline} for d in health.disk_health()]}

        def work():
            try:
                for key in keys:
                    try:
                        if key in ("junk", "disks", "boot"):              # disco e PowerShell: um por vez
                            with self._heavy:
                                self._home_put(key, readers[key]())
                        else:
                            self._home_put(key, readers[key]())
                    except Exception:
                        bugreport.log(traceback.format_exc())
                        self._home_put(key, None)
                    self._emit("home:state", self._home_build())
            finally:
                self._home_busy = False
                self._emit("home:state", self._home_build())

        self._thread(work)

    def _home_build(self):
        now = time.time()
        facts = {k: self._home_get(k)[0] for k in self._HOME_TTL}
        facts["stutter"] = fila.stutter(self._travadas.report()["events"], now)
        facts["temp"] = self._home_temp.read()
        facts["heat"] = self._travadas.heat()
        total, _, free = bk.disk_usage((os.environ.get("SystemDrive") or "C:") + "\\")
        facts["drive"] = {"free": free, "total": total}
        facts["reboot"], facts["uptime"] = health._reboot_pending(), health.uptime_days()
        snoozed = {k: v for k, v in (self._prefs.get("home_snooze") or {}).items() if v > now}
        return {"steps": fila.steps(facts, snoozed, now), "cards": fila.cards(facts, now),
                "tried": [k for k, v in (self._prefs.get("opt_tried") or {}).items() if v > now - 30 * 86400], "snoozed": sorted(snoozed),
                "scanning": self._home_busy, "admin": bk.is_admin(), "dock": self._dock_promo(now)}

    def home_state(self, scan=True, again=""):
        """O Início agora, com o que já foi lido; o que está velho é lido por trás e chega em "home:state".
        again: peça que mudou por uma ação ("close", "startup" ou "junk"), para ler de novo."""
        if again in self._HOME_TTL:
            self._home[again] = (0, None)                  # o valor velho mostraria de novo o passo já feito
        with self._home_lock:
            stale = [k for k in ("close", "startup", "limit", "junk", "disks", "boot") if self._home_get(k)[1]]
            start = bool(scan and stale and not self._home_busy)
            if start:
                self._home_busy = True
        out = self._home_build()
        if start:
            self._home_refresh(stale)
        return out

    def home_snooze(self, sid):
        now = time.time()
        d = {k: v for k, v in (self._prefs.get("home_snooze") or {}).items() if v > now}
        d[str(sid)[:80]] = now + fila.SNOOZE_DAYS * 86400
        self._prefs["home_snooze"] = d
        self._save_prefs()
        return self.home_state(False)

    def home_close(self, exes):
        shown = {a["exe"] for a in self._home_get("close")[0] or []}
        done, freed, errors = 0, 0, []
        for exe in [e for e in exes or [] if e in shown]:
            r = self._rec_close(exe)
            if r["ok"]:
                done, freed = done + 1, freed + r.get("freed_mb", 0)
            else:
                errors.append(f"{recs.nice(exe)}: {r['msg']}")
        msg = f"{done} {'programa fechado' if done == 1 else 'programas fechados'}, {freed} MB livres." if done else "Nenhum programa fechado."
        return {"ok": bool(done), "msg": msg + (" " + errors[0] if errors else "")}

    def home_startup(self, names):
        done, errors = 0, []
        for name in names or []:
            it = self._home_start.get(name)
            if it is None:
                continue
            ok, msg = startup.set_enabled(it, False)
            if ok:
                done += 1
            else:
                errors.append(f"{name}: {msg}")
        msg = f"{done} {'programa tirado' if done == 1 else 'programas tirados'} da inicialização." if done else "Não mudei nada."
        return {"ok": bool(done), "msg": msg + (" Dá para religar em Apps, Inicialização." if done else "") + (" " + errors[0] if errors else "")}

    def news_seen(self):
        self._prefs["news_seen"] = novidades.VERSAO
        settings.save(self._prefs)
        return True

    def set_theme(self, theme):
        self._prefs["theme"] = theme
        settings.save(self._prefs)
        return True

    def help_state(self):
        """Quais passos do plano de otimização você já marcou como feitos."""
        done = (self._prefs.get("help") or {}).get("done", [])
        return {"done": [d for d in done if isinstance(d, str)]}

    def help_save(self, state):
        done = [d for d in (state or {}).get("done", []) if isinstance(d, str) and len(d) < 24]
        self._prefs["help"] = {"done": done}
        settings.save(self._prefs)
        return True

    def relaunch_admin(self):
        """True se o Windows aceitou abrir como administrador (a janela atual fecha logo depois)."""
        if bk.is_admin():
            return True
        if not bk.relaunch_as_admin():                  # o usuário recusou o aviso do Windows
            return False
        betaswap.keep = True                            # a beta só está trocando de permissão: o normal não volta agora
        threading.Timer(0.6, self.quit).start()         # sair de vez: no segundo plano, só fechar a janela escondia na bandeja e o mutex ficava preso
        return True

    def reveal(self, path):
        bk.open_in_explorer(path)

    def shrink_self(self):
        """Devolve ao Windows a RAM de reserva do WebDark e do WebView2 dele (memtrim.py). Chamada 25 s depois de abrir e
        quando a janela fica escondida ou minimizada; não fecha nada. Devolve os MB liberados."""
        if self._quitting:
            return 0
        try:
            freed, _ = memtrim.shrink()
        except Exception:
            return 0
        return round(freed / (1024 * 1024))

    # ----------------------------------------------------------------- início
    def summary(self):
        def with_ram(d):
            vm = psutil.virtual_memory()
            return {**d, "ram_pct": vm.percent, "ram_used": vm.used, "ram_total": vm.total}

        def work():
            with self._heavy:
                d = bk.quick_summary(lambda part: self._emit("summary", with_ram(part)))
            self._emit("summary", {**with_ram(d), "done": True})

        self._thread(work)

    def _cpu_now(self):
        """O psutil mede desde a última chamada: duas telas pedindo em seguida recebiam 0%."""
        now = time.monotonic()
        if now - self._cpu_at >= 1:
            self._cpu_at, self._cpu_last = now, psutil.cpu_percent(interval=None)
        return self._cpu_last

    def live(self):
        """Números que mudam (CPU, memória, discos, tempo ligado): a tela pergunta a cada poucos segundos."""
        vm = psutil.virtual_memory()
        drives = []
        for d in bk.fixed_drives():
            try:
                total, used, free = bk.disk_usage(d)
                drives.append({"root": d, "total": total, "used": used, "free": free})
            except OSError:
                pass
        try:
            io = psutil.disk_io_counters()
            disk_io = io.read_bytes + io.write_bytes        # total desde que o PC ligou; a tela faz a conta por segundo
        except Exception:
            disk_io = None
        return {"cpu": self._cpu_now(), "ram_pct": vm.percent, "ram_used": vm.used, "ram_total": vm.total,
                "uptime": int(time.time() - psutil.boot_time()), "drives": drives, "disk_io": disk_io, "t": time.time()}

    _dk_lock = threading.Lock()

    def drive_kinds(self):
        """Tipo de cada unidade com letra (só leitura): {"C:": {"kind": "SSD"|"NVMe"|"HDD"|"USB"|"", "model": "..."}}.
        Um PowerShell só (Get-Partition -> Get-Disk -> Get-PhysicalDisk). Guarda depois da primeira leitura; nunca dá erro."""
        with self._dk_lock:
            cached = getattr(self, "_dkinds", None)
            if cached is not None:
                return cached
            out = {}
            script = (
                "$e='SilentlyContinue'; $pd=@{}; Get-PhysicalDisk -EA $e | % { $pd[[string]$_.DeviceId]=$_ };"
                "$dk=@{}; Get-Disk -EA $e | % { $dk[[string]$_.Number]=$_ }; $r=@{};"
                "Get-Partition -EA $e | ? { $_.DriveLetter } | % { $n=[string]$_.DiskNumber; $d=$dk[$n]; $p=$pd[$n];"
                " $r[[string]$_.DriveLetter]=@{media=[string]$p.MediaType;"
                " bus=[string]$(if($d){$d.BusType}else{$p.BusType}); model=[string]$(if($d){$d.FriendlyName}else{$p.FriendlyName})} };"
                "$r | ConvertTo-Json -Compress")
            try:
                raw = json.loads(bk.ps(script, timeout=40) or "{}")
                for letter, v in (raw.items() if isinstance(raw, dict) else []):
                    v = v if isinstance(v, dict) else {}
                    bus, media = str(v.get("bus") or "").upper(), str(v.get("media") or "").upper()
                    kind = ("NVMe" if bus == "NVME" else "USB" if bus == "USB" else
                            "SSD" if media == "SSD" else "HDD" if media == "HDD" else "")
                    out[f"{str(letter).upper()[:1]}:"] = {"kind": kind, "model": str(v.get("model") or "").strip()}
            except Exception:
                pass
            self._dkinds = out
            return out

    def ping(self):
        """Atraso até a internet em ms: tempo para abrir uma conexão TCP com o DNS da Cloudflare (1.1.1.1:443).
        Não precisa de administrador nem de programa externo. None = sem resposta em 1,5 s."""
        t0 = time.perf_counter()
        try:
            with socket.create_connection(("1.1.1.1", 443), timeout=1.5):
                pass
        except OSError:
            return None
        return round((time.perf_counter() - t0) * 1000)

    def specs(self):
        """Ficha técnica do PC. O PowerShell leva alguns segundos: roda em thread, guarda o resultado e avisa a tela."""
        if self._specs:
            self._emit_specs()
            return
        saved = cache.get("specs", max_age=7 * 86400)         # o hardware quase nunca muda: usa a cópia da última vez
        if saved and saved.get("pc") == os.environ.get("COMPUTERNAME", "") and (saved.get("data") or {}).get("cards"):
            self._specs = saved["data"]
            self._emit_specs()
            return

        def work():
            script = (
                "$e='SilentlyContinue';"
                "$cpu=Get-CimInstance Win32_Processor -EA $e|Select -First 1 Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed;"
                "$gpu=Get-CimInstance Win32_VideoController -EA $e|Select Name;"
                "$cs=Get-CimInstance Win32_ComputerSystem -EA $e|Select Manufacturer,Model;"
                "$os=Get-CimInstance Win32_OperatingSystem -EA $e|Select Caption,BuildNumber,OSArchitecture;"
                "$bb=Get-CimInstance Win32_BaseBoard -EA $e|Select Manufacturer,Product;"
                "$mem=Get-CimInstance Win32_PhysicalMemory -EA $e|Select Capacity,Speed,SMBIOSMemoryType;"
                "$dk=Get-PhysicalDisk -EA $e|Select FriendlyName,MediaType,Size;"
                "[pscustomobject]@{cpu=$cpu;gpu=@($gpu);cs=$cs;os=$os;bb=$bb;mem=@($mem);dk=@($dk)}|ConvertTo-Json -Depth 4 -Compress")
            with self._heavy:
                bk.ps_low_priority(True)
                try:
                    d = json.loads(bk.ps(script, timeout=60) or "{}")
                except ValueError:
                    d = {}
            self._specs = system.format_specs(d)
            if self._specs.get("cards"):
                cache.put("specs", {"pc": os.environ.get("COMPUTERNAME", ""), "data": self._specs})
            self._emit_specs()

        self._thread(work)

    def _emit_specs(self):
        """Manda a ficha com o limite do processador lido na hora (o resto pode vir do cache de 7 dias)."""
        def work():
            lim = limite.describe(limite.read())
            cards = [dict(c, s=f"{c['s']} • {lim['value']}") if c["k"] == "Processador" and lim["status"] != "unknown" else c
                     for c in self._specs.get("cards", [])]
            self._emit("specs", dict(self._specs, cards=cards))

        self._thread(work)

    def hw_scan(self, fresh=False):
        """Lê hardware e BIOS (só leitura) e avisa a tela. Se já tem leitura guardada, manda ela na hora e atualiza
        (fresh=True, botão "Ler de novo": só manda a leitura nova)."""
        if self._hw and not fresh:
            self._emit("hw:state", self._hw)

        def work():
            data = hwcheck.read()
            try:
                data["laptop"] = data.get("laptop") or psutil.sensors_battery() is not None   # notebook: sem XMP nem Resizable BAR na BIOS
            except Exception:
                data["laptop"] = False
            data["limit"] = limite.describe(limite.read())
            self._hw = data
            self._emit("hw:state", self._hw)

        self._thread(work)

    def drv_scan(self):
        """Aba Drivers (Limpeza): lista pacotes e instaladores antigos. A resposta vem no evento drv:done."""
        def work():
            data = {"items": [], "admin": bk.is_admin()}
            try:
                data = drivers.scan(lambda stage, done=0, total=0, name="": self._emit(
                    "drv:progress", {"stage": stage, "done": done, "total": total, "name": name}))
            finally:
                self._drivers = {i["id"]: i for i in data["items"]}
                self._emit("drv:done", data)

        self._thread(work)

    def drv_delete(self, ids):
        """Só apaga o que a última busca listou: a tela manda o número do item, não o caminho."""
        chosen = [self._drivers.pop(i) for i in ids if i in self._drivers]

        def work():
            done, failed = [], []
            try:
                for n, item in enumerate(chosen):
                    self._emit("drv:progress", {"stage": "delete", "done": n, "total": len(chosen), "name": item["name"]})
                    try:
                        ok, msg = drivers.delete(item)
                    except Exception as e:                     # um item que falha não para os outros
                        ok, msg = False, str(e)[:120]
                    if ok:
                        done.append(item["id"])
                    else:
                        self._drivers[item["id"]] = item
                        failed.append(f"{item['name']}: {msg}")
            finally:
                self._emit("drv:deleted", {"done": done, "failed": failed})

        self._thread(work)

    def limits_read(self):
        """Aba Limitações: o que dá para ver sem forçar o PC. A resposta vem no evento lim:state."""
        self._thread(lambda: self._emit("lim:state", {"rows": limitacoes.read(), "running": self._lim.running}))

    def limits_test(self):
        """Teste curto com todos os núcleos ocupados. O resultado vem no evento lim:test."""
        if self._cfg.enabled:                                 # o vigia baixa o clock e o teste acusaria limite
            return {"msg": "Desligue o vigia de temperatura (Saúde, Temperatura) e teste de novo."}
        if self._testing():
            return {"msg": "Espere o outro teste terminar."}
        self._lim.start(lambda rows: self._emit("lim:test", {"rows": rows}))
        return {}

    def limits_cancel(self):
        self._lim.cancel()
        return {}

    def hw_save_report(self, checks):
        """Salva o relatório de hardware e BIOS num .txt escolhido pelo usuário."""
        if not self._window:
            return {"ok": False, "msg": "Janela indisponível."}
        try:
            text = hwcheck.report_text(self._hw or {}, checks or [])
            picked = self._window.create_file_dialog(webview.SAVE_DIALOG, save_filename="WebDark - hardware e BIOS.txt",
                                                     file_types=("Texto (*.txt)",))
            if not picked:
                return {"ok": False, "msg": ""}
            path = picked if isinstance(picked, str) else picked[0]
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                f.write(text)
            return {"ok": True, "path": path}
        except Exception as e:
            return {"ok": False, "msg": f"Não consegui salvar: {e}"}

    def bios_reboot(self):
        """Reinicia o PC direto na tela da BIOS/UEFI. Não muda nada nela."""
        if not bk.is_admin() or ((self._hw or {}).get("bios") or {}).get("mode") != "UEFI":
            return False
        try:
            subprocess.Popen(["shutdown", "/r", "/fw", "/t", "5"], creationflags=bk.CREATE_NO_WINDOW)
            return True
        except Exception:
            return False

    def _quick_cleaners(self):
        return [c for c in bk.make_cleaners(old_bin=True) if c.default and (bk.is_admin() or not c.admin)]

    def quick_clean(self, keys=None):
        def work():
            cleaners = [c for c in self._quick_cleaners() if keys is None or c.key in keys]
            before = bk.disk_usage("C:\\")[2]
            total = 0
            for i, c in enumerate(cleaners):
                self._emit("clean:step", {"i": i, "n": len(cleaners), "name": c.name})
                freed = bk.run_cleaner(c)
                total += freed
                self._prefs.setdefault("junk_left", {})[c.key] = c.size      # sobrou (em uso)
            self._save_prefs()
            bk.history_add("Faxina rápida", total)
            self._emit("clean:done", {"freed": total, "before": before, "after": bk.disk_usage("C:\\")[2]})

        self._thread(work, done=("clean:done", {"freed": 0, "error": True}))

    # ------------------------------------------------------------ segurança (temperatura)
    def _sec_cfg(self):
        c = self._cfg
        return {**asdict(c), "limit": c.limit, "crit": c.crit,
                "modes": {"gamer": "Gamer", "careful": "Cuidadoso", "very": "Bem cuidadoso"}}

    def sec_state(self):
        return self._sec_cfg()

    def sec_open(self, flag):
        self._sec_open = bool(flag)
        return True

    def sec_save(self, patch):
        c = self._cfg
        if "curve" in patch:
            curve = thermal.valid_curve(patch["curve"])
            if not curve:
                return {"ok": False, **self._sec_cfg()}
            c.curve[:] = curve
            c.curve_set = True
        if "enabled" in patch:
            c.enabled = bool(patch["enabled"])
        if "sound" in patch:
            c.sound = bool(patch["sound"])
        if patch.get("overlay") in ("always", "hot", "never"):
            c.overlay = patch["overlay"]
        if "warn" in patch:
            c.warn = int(patch["warn"])
        if c.warn >= c.limit:
            c.warn = c.limit - 1
        thermal.save_config(c)
        self._overlay_hide_if_needed()
        return {"ok": True, **self._sec_cfg()}

    def sec_preset(self, mode):
        if mode not in thermal.CURVE_MODES:
            return {"ok": False}
        curve, warn = thermal.make_curve(self._cfg.tj, mode)
        return self.sec_save({"curve": curve, "warn": warn})

    def sec_suggest(self):
        def work():
            name = cpu.info()[0]
            self._cfg.cpu_name, self._cfg.tj = name, thermal.guess_tjmax(name)
            curve, warn = thermal.make_curve(self._cfg.tj, "gamer")
            self._emit("sec:cfg", self.sec_save({"curve": curve, "warn": warn}))

        self._thread(work)

    def sec_import(self, text):
        try:
            data = json.loads(str(text).strip())
            curve = thermal.valid_curve(data["curve"])
            warn = int(data.get("warn", 80))
        except (ValueError, KeyError, TypeError):
            curve = None
        if not curve:
            return {"ok": False}
        return self.sec_save({"curve": curve, "warn": min(warn, curve[0][0] - 1)})

    def sec_events(self):
        return {"events": [list(e) for e in thermal.recent_events(30)], "hot7": thermal.hot_events_last_days(7)}

    def sec_procs(self):
        groups = sorted(system.process_groups(), key=lambda g: -g.cpu)[:5]
        return [{"name": g.name, "cpu": round(g.cpu, 1)} for g in groups]

    def _sec_payload(self):
        g = self._guard
        r = g.reading or {}
        return {"cpu": r.get("cpu"), "gpu": r.get("gpu"), "mhz": r.get("mhz"), "util": r.get("util"), "state": g.state,
                "throttled": g.throttled, "cur_max": g.cur_max, "enabled": self._cfg.enabled,
                "history": [[h[1], h[2], h[3]] for h in g.history]}

    # --- vigia (roda sozinho; só liga o sensor se a proteção estiver ativada ou a aba aberta)
    def _guard_loop(self):
        while not self._quitting:
            time.sleep(2)
            try:
                self._guard_step()
            except Exception as e:
                print("vigia:", e)

    def _guard_step(self):
        cfg, g = self._cfg, self._guard
        if not (cfg.enabled or self._sec_open):
            if g.throttled:
                g.restore()
            self._sensor.stop()
            g.reading, g.state = None, thermal.NOSENSOR
            self._overlay_hide()
            return
        self._sensor.start()
        g.tick()
        if cfg.enabled:
            self._guard_ui()
        else:
            g.alert = None
            self._overlay_hide()
        if self._sec_open:
            self._emit("sec:tick", self._sec_payload())

    def _guard_ui(self):
        g, cfg = self._guard, self._cfg
        if g.alert:
            if cfg.sound:
                try:
                    winsound.MessageBeep(winsound.MB_ICONHAND if g.alert in (thermal.HOT, thermal.CRIT) else winsound.MB_ICONEXCLAMATION)
                except Exception:
                    pass
            g.alert = None
        hot = thermal.RANK[g.state] >= thermal.RANK[thermal.WARN] or g.throttled
        if cfg.overlay == "always" or (cfg.overlay == "hot" and hot):
            level = thermal.WARN if (g.state == thermal.OK and g.throttled) else g.state
            color = overlay.COLORS.get(level, overlay.COLORS[thermal.OK])
            if level == thermal.CRIT:
                self._blink = not self._blink
                color = overlay.BLINK if self._blink else color
            self._overlay_update(overlay.describe(g.reading, g.state, g.throttled, g.cur_max), color)
        else:
            self._overlay_hide()

    def _overlay_hide_if_needed(self):
        if not self._cfg.enabled or self._cfg.overlay == "never":
            self._overlay_hide()

    def make_overlay(self):
        """Cria a janelinha da temperatura (escondida, sempre por cima)."""
        try:
            scr = webview.screens[0]
            kw = dict(x=scr.width - 396, y=16)
        except Exception:
            kw = {}
        try:
            self._overlay = webview.create_window("WebDark temperatura", html=OVERLAY_HTML, width=380, height=48, frameless=True,
                                                  on_top=True, hidden=True, easy_drag=True, resizable=False, focus=False,
                                                  background_color="#111111", **kw)
        except TypeError:
            self._overlay = webview.create_window("WebDark temperatura", html=OVERLAY_HTML, width=380, height=48, frameless=True,
                                                  on_top=True, hidden=True, easy_drag=True, resizable=False, **kw)

    def _overlay_create(self):
        """A janelinha da temperatura só nasce na primeira vez que precisa aparecer. Escondida desde a abertura, ela
        custava um WebView2 inteiro (outro processo de página, uns 50 MB) para quase ninguém ver."""
        if self._overlay is None and not self._quitting:
            try:
                self.make_overlay()
                self._overlay.events.loaded.wait(5)
            except Exception:
                pass
        return self._overlay

    def _overlay_update(self, text, color):
        ov = self._overlay or self._overlay_create()
        if ov is None:
            return
        if (text, color) != self._ov_last:
            self._ov_last = (text, color)
            try:
                ov.evaluate_js(f"setBox({json.dumps(text)},{json.dumps(color)})")
            except Exception:
                return
        if not self._ov_visible:
            self._ov_visible = True
            ov.show()

    def _overlay_hide(self):
        if self._overlay is not None and self._ov_visible:
            self._ov_visible = False
            try:
                self._overlay.hide()
            except Exception:
                pass

    # --------------------------------------------------- bandeja, segundo plano, janela
    def attach(self, window, frame=None):
        self._window = window
        self._frame = frame                                   # winframe.Frame: moldura própria (janela sem a barra do Windows)
        window.events.closing += self._on_closing
        self._lean.attach(window, frame)

    # botões e bordas da moldura própria (web/index.html: .winctl e .grip)
    def win_min(self):
        self._window.minimize()
        threading.Timer(4.0, self.shrink_self).start()         # minimizado ninguém usa a página: solta a RAM de reserva

    def win_max(self):
        """Maximiza ou volta ao tamanho anterior. Devolve True se ficou maximizada."""
        return bool(self._frame and self._frame.toggle_max())

    def win_close(self):
        """Mesmo caminho do X do Windows: vai para a bandeja ou pergunta, se for o caso."""
        if self._on_closing():                 # já desligou tudo (_shutdown); o closing de novo passa direto (_quitting)
            try:
                self._window.destroy()
            finally:
                threading.Timer(2.0, lambda: os._exit(0)).start()

    def win_refresh(self):
        """A página voltou a ficar visível (bandeja, outro .exe trazendo a janela, fim de minimizar): refaz a moldura."""
        if self._frame:
            self._frame.refresh()

    def win_rect(self):
        r = self._frame.rect() if self._frame else None
        if not r:
            return None
        mw, mh = self._frame._min()
        return {"x": r[0], "y": r[1], "w": r[2], "h": r[3], "max": self._frame.maximized, "minw": mw, "minh": mh}

    def win_place(self, x, y, w, h):
        """A página arrasta uma borda e manda a posição nova (em pixels da tela)."""
        if self._frame:
            self._frame.forget_max()
            self._frame.place(x, y, w, h)

    def _on_closing(self):
        if self._quitting:
            return True
        if self._prefs.get("background") and self._tray is not None:
            self._window.hide()
            threading.Timer(4.0, self.shrink_self).start()     # na bandeja: solta a RAM de reserva
            return False
        g = self._guard
        temp = (g.reading or {}).get("cpu")
        if g.throttled and temp is not None and temp >= self._cfg.warn:
            self._emit("confirm_close", True)       # a tela pergunta e chama quit() se o usuário confirmar
            return False
        self._shutdown()
        return True

    def _shutdown(self):
        self._quitting = True

        def step(fn, *args, **kw):
            """Um passo que falha não pode deixar os outros sem desfazer (app congelado, plano de energia, curva)."""
            try:
                fn(*args, **kw)
            except Exception:
                bugreport.log(traceback.format_exc())
        step(self._famous.cancel)
        if getattr(self, "_bench", None) and self._bench.running and not bench.load().get("boot"):     # sem reinício marcado: devolve agora
            step(self._bench.cancel)
        step(self._popup.close)
        step(self._lean.shutdown)                      # a página precisa estar acordada para fechar
        step(self._gm.shutdown)                        # Modo game desfaz o que fez
        step(self._usage.stop)                         # grava o histórico de uso
        step(self._freezer.shutdown)                   # nada fica congelado depois que o WebDark fecha
        step(self._memwatch.stop)                      # grava um aperto de RAM que ainda estava aberto
        step(self._travadas.stop)                      # fecha o PresentMon e a caixa-preta
        step(self._guard.restore)
        step(self._sensor.stop)
        if self._tray:
            step(self._tray.stop)
        if self._upd_path and self._auto_on() and self._update is not None:
            # já baixada: troca o .exe ao sair, sem reabrir. Se falhar, fica o atual e na próxima abertura baixa de novo
            step(self._apply_update, self._upd_path, self._update, restart=False)
        if BETA:                                       # aqui, e não só no fim do main: a saída tem um os._exit com prazo
            step(betaswap.hand_back, gamequiet.launch_user)
        step(netopt.netmon_stop)                       # medidor de rede por app (netmon.py), se estiver ligado
        self._bg_stop.set()
        if self._overlay is not None:                  # a janelinha escondida manteria o programa vivo
            step(self._overlay.destroy)
            self._overlay = None

    def quit(self):
        self._shutdown()
        try:
            self._window.destroy()
        finally:
            threading.Timer(2.0, lambda: os._exit(0)).start()

    def _show_window(self):
        try:
            self._window.show()
            self._window.restore()
        except Exception:
            pass
        if self._frame:
            self._frame.refresh()              # nasceu escondida (abrir com o Windows): tira o "layered" e arredonda os cantos

    def autostart_get(self):
        """Abrir com o Windows (tarefa agendada): sempre ligado na cópia instalada (installer.ensure_autostart na abertura).
        Não tem mais botão para desligar."""
        return {"available": installer.is_installed(), "on": installer.autostart_on()}

    def bg_get(self):
        return {"on": bool(self._prefs.get("background")), "minutes": int(self._prefs.get("scan_minutes", 60))}

    def bg_set(self, on, minutes):
        self._prefs["scan_minutes"] = int(minutes)
        if on:
            if not self._tray_start():
                return {"ok": False}
        else:
            self._tray_stop()
        self._prefs["background"] = bool(on)
        settings.save(self._prefs)
        return {"ok": True}

    def _tray_start(self):
        if self._tray is not None:
            return True
        try:
            self._tray = Tray(_Direct(), icon_path(), TITLE, self._show_window, lambda: self._quiet_scan(True), self.quit)
            self._tray.start()
        except Exception:
            self._tray = None
            return False
        self._bg_stop = stop = threading.Event()

        def loop():
            if stop.wait(60):
                return
            while not stop.is_set():
                if self._gm.current_game() is None:     # jogando: não varre pastas de lixo (fica para a próxima)
                    self._quiet_scan(False)
                if stop.wait(max(5, int(self._prefs.get("scan_minutes", 60))) * 60):
                    return

        threading.Thread(target=loop, daemon=True).start()
        return True

    def _tray_stop(self):
        self._bg_stop.set()
        if self._tray:
            self._tray.stop()
            self._tray = None

    def _playing(self):
        """Um jogo aberto agora (Modo game ligado)? Tarefas do próprio WebDark esperam ele fechar."""
        try:
            return self._gm.current_game() is not None
        except Exception:
            return False

    def _quiet_scan(self, force):
        if not force and self._playing():
            return                                             # varredura da bandeja: fica para a próxima volta
        def work():
            d = bk.quick_summary()
            msgs = []
            if d["free"] / d["total"] < 0.15:
                msgs.append(f"Só {bk.fmt_size(d['free'])} livres no C:.")
            if d.get("junk", 0) > 2 * 1024 ** 3:
                msgs.append(f"Dá pra limpar {bk.fmt_size(d['junk'])} de lixo seguro.")
            now = time.time()
            if msgs and (force or now - self._prefs.get("last_notice", 0) > 12 * 3600):
                self._prefs["last_notice"] = now
                settings.save(self._prefs)
                if self._tray:
                    self._tray.notify(TITLE, " ".join(msgs) + " Abra o programa para limpar.")
            elif force and self._tray:
                self._tray.notify(TITLE, "Tudo certo por aqui. Nada importante para limpar.")

        self._thread(work)

    # ------------------------------------------------------------ atualização
    def update_check(self):
        """Confere o GitHub agora e de novo a cada 6 horas enquanto o programa estiver aberto."""
        def work():
            if not self._update_cleaned:               # sobras de uma troca que falhou (WebDark.exe.new, %TEMP%)
                self._update_cleaned = True
                updater.cleanup()
            self.update_check_now()
            self._dock_maintain()
            t = threading.Timer(6 * 3600, self.update_check)
            t.daemon = True
            t.start()

        self._thread(work)

    def _dock_maintain(self):
        """A dock se atualiza separada do WebDark. Jogando, fica para a próxima volta (a troca fecha e reabre a dock)."""
        if self._playing():
            return
        try:
            dock.maintain()
        except Exception:
            pass                                       # sem rede ou arquivo preso: tenta de novo em 6 h

    def _self_ok(self, up):
        """Dá para o app se trocar sozinho? Precisa ser o .exe, ter o SHA-256 do GitHub e a pasta aceitar escrita.
        Senão a tela oferece a página de download (sem baixar à toa)."""
        return updater.can_self_update() and bool(up.sha256) and updater.can_write_exe_dir()

    def _apply_update(self, path, up, args="", restart=True):
        """updater.apply uma vez só, mesmo com a saída e a instalação automática ao mesmo tempo. Se falhar, apaga o
        arquivo baixado (na próxima checagem baixa de novo) e libera para tentar outra vez."""
        if self._bench.running:
            raise RuntimeError("O benchmark está rodando. Atualize depois.")
        with self._upd_lock:
            if self._upd_applied:
                raise RuntimeError("A atualização já está sendo instalada.")
            self._upd_applied = True
            try:
                updater.apply(path, args, restart=restart, sha256=up.sha256)
            except Exception:
                self._upd_applied = False
                if self._upd_path == path:
                    self._upd_path = None
                updater.discard(path)
                raise

    def update_check_now(self):
        """-> {"found": bool, "version": str}. Se achar, avisa a tela (banner no topo e botão na lateral)."""
        up = None if BETA else updater.check()          # a beta nunca se troca sozinha pelo lançamento normal
        if not up:
            return {"found": False, "version": VERSION}
        self._update = up
        can_self = self._self_ok(up)
        auto = self._auto_on() and can_self
        self._emit("update:available", {"version": up.version, "size": up.size, "notes": up.notes[:600],
                                         "can_self": can_self, "auto": auto,
                                         "ready": self._upd_path is not None})
        if auto:
            self._auto_update(up)
        return {"found": True, "version": up.version}

    # Atualização automática (ligada por padrão; desliga em Configurações). Baixa em segundo plano com a thread em
    # modo "background" do Windows e freia pela carga do PC (updater.pace). Instala só com a janela fora de uso
    # (fechada na bandeja ou minimizada) e o PC sem carga pesada; ou na saída, sem reabrir.
    def _auto_on(self):
        return self._prefs.get("auto_update", True) is not False

    def update_auto_get(self):
        return {"on": self._auto_on(), "can": updater.can_self_update()}

    def update_auto_set(self, on):
        self._prefs["auto_update"] = bool(on)
        settings.save(self._prefs)
        if on and self._update is not None and self._self_ok(self._update):
            self._auto_update(self._update)
        return {"ok": True}

    def _window_in_use(self):
        return bool(self._frame and self._frame.in_use())

    _UPD_IDLE = 180          # s sem mexer no mouse/teclado antes de instalar sozinho (jogando conta como uso)

    def _can_install_now(self):
        """Instalar sozinho fecha e reabre o app, o que desfaz o Modo game e para o vigia de temperatura:
        só com a janela fora de uso, nenhum jogo detectado, ninguém usando o PC há 3 min e sem carga pesada."""
        return (not self._window_in_use() and self._gm.current_game() is None
                and updater.idle_seconds() >= self._UPD_IDLE and updater.load() < 2)

    def _auto_update(self, up):
        if self._upd_busy:
            return
        self._upd_busy = True

        def work():
            bk.low_priority()
            try:
                if self._upd_path is None:
                    self._upd_path = updater.download(up, None, updater.pace)
                    self._emit("update:ready", {"version": up.version})
                while not self._quitting and self._auto_on():
                    if self._can_install_now():
                        # volta escondido, perto do relógio. Se falhar, _apply_update apaga o arquivo e a próxima
                        # checagem (6 h) baixa de novo
                        self._apply_update(self._upd_path, up, installer.AUTOSTART_ARG)
                        time.sleep(0.8)
                        self.quit()
                        return
                    time.sleep(60)
            except Exception:
                pass
            finally:
                self._upd_busy = False

        threading.Thread(target=work, daemon=True).start()

    def update_apply(self):
        up = self._update
        if up is None:
            return False
        if not self._self_ok(up):
            webbrowser.open(f"https://github.com/{REPO}/releases/latest")
            return True

        def work():
            tick = self._throttled("update:progress", 0.15)
            try:
                path = self._upd_path or updater.download(up, lambda f: tick({"frac": f}))
                self._apply_update(path, up)
            except Exception as e:
                self._emit("update:failed", str(e))
                return
            self._emit("update:progress", {"frac": 1.0, "restart": True})
            time.sleep(0.8)
            self.quit()

        self._thread(work)
        return True

    # ------------------------------------------------------------------ rede
    def _need_admin(self):
        return None if bk.is_admin() else {"ok": False, "msg": "Precisa de administrador. Use “Reabrir como administrador”."}

    def net_scan(self):
        """Adaptadores, Wi-Fi, potência fora do padrão, Otimização de Entrega e limites ativos (leva uns 4 s)."""
        return {**netopt.adapters_info(), "delivery": netopt.delivery_state(), "limits": netopt.qos_list(), "dns_now": netopt.current_dns()}

    def net_dns_test(self):
        def work():
            res = netopt.dns_benchmark(lambda n, total: self._emit("net:dns_progress", {"n": n, "total": total}))
            self._emit("net:dns", res)

        self._thread(work)

    def net_dns_set(self, primary, secondary):
        if primary not in {s[1] for s in netopt.DNS_SERVERS} or secondary not in {s[2] for s in netopt.DNS_SERVERS} | {""}:
            return {"ok": False, "msg": "Esse DNS não é da lista."}
        denied = self._need_admin()
        if denied:
            return denied
        ok, msg = netopt.set_dns(primary, secondary)
        return {"ok": ok, "msg": msg}

    def net_dns_reset(self):
        denied = self._need_admin()
        if denied:
            return denied
        ok, msg = netopt.reset_dns()
        return {"ok": ok, "msg": msg}

    def net_tx_reset(self, adapter, keyword):
        denied = self._need_admin()
        if denied:
            return denied
        ok, msg = netopt.reset_tx_power(adapter, keyword)
        return {"ok": ok, "msg": msg}

    def net_delivery_set(self, p2p_off, cap):
        denied = self._need_admin()
        if denied:
            return denied
        ok, msg = netopt.delivery_set(p2p_off, cap)
        return {"ok": ok, "msg": msg, **netopt.delivery_state()}

    def net_apps(self):
        return netopt.net_apps()

    def net_rate(self):
        """Bytes recebidos e enviados até agora, por placa de rede real, e a hora. A aba Conexão calcula a velocidade."""
        return netopt.net_rate()

    def net_top(self):
        """Apps que mais usam a rede agora: bytes por segundo com administrador (netmon.py), conexões abertas sem."""
        return netopt.net_top(bk.is_admin())

    def net_limit(self, app, kbytes):
        denied = self._need_admin()
        if denied:
            return denied
        ok, msg = netopt.qos_limit(app, kbytes)
        return {"ok": ok, "msg": msg, "limits": netopt.qos_list()}

    def net_unlimit(self, name):
        denied = self._need_admin()
        if denied:
            return denied
        ok, msg = netopt.qos_remove(name)
        return {"ok": ok, "msg": msg, "limits": netopt.qos_list()}

    def net_drivers(self):
        self._thread(lambda: self._emit("net:drivers", netopt.net_drivers()))

    def net_driver_updates(self):
        self._thread(lambda: self._emit("net:drvupd", netopt.driver_updates()))

    def net_open(self, what):
        """Abre telas do próprio Windows: drivers opcionais do Windows Update, Localização, Gerenciador de Dispositivos."""
        target = {"wu": "ms-settings:windowsupdate-optionalupdates", "wupdate": "ms-settings:windowsupdate",
                  "location": "ms-settings:privacy-location", "devmgr": "devmgmt.msc"}.get(what)
        if target:
            os.startfile(target)
        return bool(target)

    def net_driver_search(self, name):
        webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(f"{name} driver download"))

    def net_repair(self, kind):
        gens = {"renew": netopt.repair_renew, "reset": netopt.repair_reset, "all": netopt.repair_all}
        if kind not in gens or (kind != "renew" and not bk.is_admin()):
            return False
        self._stream(gens[kind], "net:log", "net:repair_done")
        return True

    # ------------------------------------------------------------------ saúde
    def health_scan(self):
        def work():
            self._emit("health:stage", "disks")
            try:
                self._emit("health:disks", [asdict(d) for d in health.disk_health()])
            except Exception:
                self._emit("health:disks", [])
            self._emit("health:stage", "diag")
            self._emit("health:diag", health.diagnose())

        self._thread(work)

    def updates_check(self):
        self._thread(lambda: self._emit("health:upd", system.check_updates_and_drivers(lambda k: self._emit("health:ustage", k))))

    def repair(self, kind):
        gens = {"sfc": health.sfc, "dism": health.dism_restore, "chkdsk": health.chkdsk_scan, "dns": health.flush_dns}
        if kind not in gens:
            return False
        if kind != "dns" and not bk.is_admin():
            return False
        self._stream(gens[kind], "health:log", "health:repair_done")
        return True

    # ------------------------------------------------------------ desempenho
    def power_info(self):
        return {"plans": [{"guid": g, "name": n, "active": a} for g, n, a in health.power_plans()], "battery": health.has_battery()}

    def power_set(self, guid):
        return health.set_power_plan(guid)

    def power_quick(self, kind):
        guid = health.ensure_plan(kind)
        return bool(guid and health.set_power_plan(guid))

    def power_timeouts(self, monitor_min, sleep_min):
        health.set_timeouts(int(monitor_min), int(sleep_min))
        return True

    def search_index(self):
        """Nome, texto e tela de cada ajuste para a pesquisa. Não lê o estado (rápido)."""
        all_ = list(tweaks.make_tweaks())
        all_ += [t for t in list(system.SYS_TWEAKS) + list(regtweaks.REG_TWEAKS) if not t.legacy]
        return [{"key": t.key, "name": t.name, "desc": t.desc, "screen": t.screen} for t in all_]

    def tweaks_list(self):
        self._tweaks = {t.key: t for t in tweaks.make_tweaks()}
        out = []
        for t in self._tweaks.values():
            try:
                on = bool(t.is_on())
            except Exception:
                on = False
            out.append({"key": t.key, "name": t.name, "desc": t.desc, "on": on, "privacy": t.privacy,
                        "screen": t.screen, "group": t.group, "risk": t.risk, "auto": t.auto, "pref": not t.auto})
        return out

    def tweak_set(self, key, on):
        t = self._tweaks.get(key)
        if t is None:
            return False
        try:
            t.apply(bool(on))
            undo.mark(key, bool(on))
            return True
        except Exception:
            return False

    def systweaks_scan(self, force=False):
        """Lê o estado dos ajustes de sistema e manda o evento sys:state.
        Abertura rápida: se já leu há menos de 2 min, devolve a leitura guardada; se tem cópia em disco (cache.py), mostra
        ela na hora (`cached: true`) enquanto a leitura de verdade roda. `force=True` (depois de aplicar algo) lê de novo."""
        last = self._scan_last
        if not force and last and time.time() - last[0] < 120:
            self._emit("sys:state", last[1])
            return
        if self._scan_busy:
            return
        self._scan_busy = True
        disk = cache.get("sysscan") if last is None else None
        if disk:
            self._emit("sys:state", {**disk, "cached": True})

        def work():
            try:
                with self._heavy:                       # uma leitura pesada por vez (varredura, ficha técnica, resumo da faxina)
                    bk.ps_low_priority(True)               # e com prioridade baixa: não disputa CPU com o jogo nem com a janela
                    payload = self._scan_payload()
                self._scan_last = (time.time(), payload)
                cache.put("sysscan", payload)
                self._emit("sys:state", payload)
            finally:
                self._scan_busy = False

        self._thread(work)

    def _scan_payload(self):
        # os scripts de leitura do PowerShell rodam juntos, num processo só (regtweaks.batch); eram uns 10, um por ajuste
        # SSD ou HDD do C: não muda: lê uma vez por mês (era o trecho mais lento da varredura, ~2,5 s)
        kind = cache.get("diskkind", max_age=30 * 86400)
        extra = {"svc": system.service_script()}
        if kind is None:
            extra["disk"] = system.DISK_KIND_SCRIPT
        with regtweaks.batch(extra) as pre:
            states = system.service_states(pre.get("svc"))
            if kind is None:
                kind = system.system_disk_kind(pre.get("disk"))
                if kind:
                    cache.put("diskkind", kind)
            self._disk_kind = kind
            items = []
            laptop = self._laptop()
            for t in system.SYS_TWEAKS:
                on = system.tweak_state(t, states)
                if t.legacy and not on:
                    continue
                manual = system.can_manual(t, states)
                items.append({"key": t.key, "name": t.name, "desc": t.desc, "on": bool(on), "available": on is not None,
                              "warning": system.warning_text(t, kind, manual), "group": t.group, "reboot": t.reboot,
                              "screen": t.screen, "risk": t.risk, "manual": manual})
            for t in regtweaks.REG_TWEAKS:
                if t.only_if is not None:
                    try:
                        if not t.only_if():
                            continue
                    except Exception:
                        pass
                on = regtweaks.state(t)
                if t.legacy and not on:
                    continue
                items.append({"key": t.key, "name": t.name, "desc": t.desc, "on": bool(on), "available": on is not None,
                              "warning": regtweaks.warning_text(t, kind), "group": t.group, "reboot": t.reboot,
                              "screen": t.screen, "risk": t.risk, "auto": self._auto_ok(t, laptop)})
        return {"items": items, "kind": kind, "trim": system.trim_status()}

    def systweak_set(self, key, on, mode=None):
        t = next((x for x in system.SYS_TWEAKS if x.key == key), None)
        rt = None if t else next((x for x in regtweaks.REG_TWEAKS if x.key == key), None)
        t = t or rt
        if t is None or not bk.is_admin() or (t.legacy and on):   # ajuste antigo: só desfazer
            return False
        if self._testing():                                    # mudar no meio estraga a medição
            self._emit("sys:applied", {"key": key, "ok": False, "on": not on, "msg": "Espere o teste terminar.", "note": ""})
            return True

        def work():
            note = ""
            try:
                if on and not self._restore_done:
                    ok, note = bk.create_restore_point("WebDark - antes de ajustes de sistema")
                    self._restore_done = ok
                ok, msg = regtweaks.apply(rt, bool(on)) if rt else system.apply_tweak(t, bool(on), mode == "Manual")
                undo.mark(key, bool(on), ok)
                self._scan_last = None                  # a leitura guardada ficou velha: a próxima varredura lê de novo
                if ok and t.reboot:
                    note = (note + "  " if note else "") + "Reinicie o PC para valer."
            except Exception as e:                      # a tela espera este evento: responde mesmo com erro
                ok, msg = False, str(e)[:200] or "Erro inesperado."
            self._emit("sys:applied", {"key": key, "on": bool(on), "ok": ok, "msg": msg, "note": note})

        self._thread(work)
        return True

    # gastam bateria e esquentam: o "Otimizar tudo" pula em notebook (continuam disponíveis para ligar à mão)
    _OPT_BATTERY = frozenset({"throttle", "cpu_perf", "pcie_aspm", "usb_suspend", "nic_power", "timer"})

    @staticmethod
    def _laptop():
        try:
            return bool(health.is_laptop())
        except Exception:
            return False

    def _auto_ok(self, t, laptop):
        """O ajuste entra nas ações em lote ("Otimizar tudo" e "Aplicar os sem risco")? Não entra se `auto_if` disser
        que não (MPO, RAM) nem, em notebook, os que gastam bateria (_OPT_BATTERY). Continua dando para ligar à mão."""
        if laptop and t.key in self._OPT_BATTERY:
            return False
        if t.auto_if is not None:
            try:
                return bool(t.auto_if())
            except Exception:
                return True
        return True

    def optimize_all(self):
        """Otimizar tudo: liga, um por um, os ajustes SEM risco (risk == "") que estão desligados.
        Ajustes de risco médio ou alto nunca entram. Sem administrador, só os do usuário (HKCU).
        Antes do primeiro ajuste de sistema cria um ponto de restauração.
        Eventos: opt:progress {i, n, name} e opt:done {applied, failed, reboot, admin, note}."""
        if self._opt_running:
            return False
        self._opt_running = True
        admin = bk.is_admin()
        applied, failed = [], []

        def work():
            try:
                todo = []                                     # (tipo, ajuste)
                for t in tweaks.make_tweaks():
                    if t.risk or not t.auto:
                        continue
                    try:
                        if not t.is_on():
                            todo.append(("user", t))
                    except Exception:
                        pass
                laptop = self._laptop()
                battery_skip = 0
                if admin:
                    with regtweaks.batch({"svc": system.service_script()}) as pre:     # leituras do PowerShell num processo só
                        states = system.service_states(pre.get("svc"))
                        for t in system.SYS_TWEAKS:
                            if not t.risk and not t.legacy and system.tweak_state(t, states) is False:
                                todo.append(("sys", t))
                        for t in regtweaks.REG_TWEAKS:
                            if t.risk or t.legacy:
                                continue
                            if t.only_if is not None:
                                try:
                                    if not t.only_if():
                                        continue
                                except Exception:
                                    pass
                            if regtweaks.state(t) is False:
                                if self._auto_ok(t, laptop):
                                    todo.append(("reg", t))
                                elif laptop and t.key in self._OPT_BATTERY:
                                    battery_skip += 1
                n, note = len(todo), ""
                tried = self._prefs.setdefault("opt_tried", {})     # o Início não oferece de novo o que já foi tentado
                tried.update({t.key: time.time() for _, t in todo})
                self._save_prefs()
                if any(k != "user" for k, _ in todo) and not self._restore_done:
                    self._emit("opt:progress", {"i": 0, "n": n, "name": "Criando um ponto de restauração"})
                    ok, note = bk.create_restore_point("WebDark - antes de Otimizar tudo")
                    self._restore_done = ok
                    if not ok:                        # sem ponto de restauração, não mexe no sistema
                        todo = [x for x in todo if x[0] == "user"]
                        n = len(todo)
                        note = (f"Não consegui criar o ponto de restauração ({note}). Liguei só os ajustes do usuário; "
                                "os do sistema ficaram de fora.")
                if battery_skip:
                    note = (note + " " if note else "") + ("Notebook: deixei de fora os ajustes que gastam mais "
                                                           "bateria; ligue à mão se quiser, quando estiver na tomada.")
                reboot = False
                for i, (kind, t) in enumerate(todo, 1):
                    self._emit("opt:progress", {"i": i, "n": n, "name": t.name})
                    try:
                        if kind == "user":
                            t.apply(True)
                            ok, msg = True, ""
                        elif kind == "reg":
                            ok, msg = regtweaks.apply(t, True)
                        else:
                            ok, msg = system.apply_tweak(t, True)
                    except Exception as e:
                        ok, msg = False, str(e)
                    undo.mark(t.key, True, ok)
                    (applied if ok else failed).append({"key": t.key, "name": t.name, "msg": msg})
                    reboot = reboot or (ok and bool(getattr(t, "reboot", False)))
                self._emit("opt:done", {"applied": applied, "failed": failed, "reboot": reboot, "admin": admin, "note": note})
            finally:
                self._opt_running = False

        self._thread(work, done=("opt:done", {"applied": applied, "failed": failed, "reboot": False, "admin": admin,
                                              "note": "Parei no meio por um erro. O que já foi ligado continua ligado."}))
        return True

    def trim_enable(self):
        return bk.is_admin() and system.enable_trim()

    def optimize_disk(self):
        if not bk.is_admin():
            return False
        kind = self._disk_kind
        self._stream(lambda: system.optimize_drive(kind), "perf:log", "perf:opt_done")
        return True

    def clock_info(self):
        def work():
            name, base, threads = cpu.info()
            self._emit("perf:clock", {"name": name, "base": base, "threads": threads, "snap": cpu.snapshot_unlocked(),
                                      "presets": {k: list(v) for k, v in cpu.PRESETS.items()}, "boost_modes": cpu.BOOST_MODES})

        self._thread(work)

    def clock_apply(self, mn, mx, boost, mhz):
        self._thread(lambda: cpu.apply(int(mn), int(mx), None if boost is None else int(boost), None if mhz is None else int(mhz)))
        return True

    def clock_live(self):
        try:
            r = cpu.live()
        except Exception:
            r = None
        return {"mhz": r[0], "util": r[1]} if r else None

    # ---------------------------------------------------------------- jogos
    def game_scan(self):
        """Verificação para jogos (uns 3 s, PowerShell + varredura das pastas de jogos). Responde no evento game:scan."""
        def work():
            gamecheck.on_stage = lambda k: self._emit("game:stage", k)
            d = gamecheck.scan()
            self._games = d.pop("games")
            d["game_names"] = [g["name"] for g in self._games]
            d["gpu_pref_written"] = len(self._prefs.get("gpu_pref_written", []))
            try:
                d["hdd_games"] = gamecheck.games_on_hdd(self.drive_kinds())
            except Exception:
                d["hdd_games"] = None
            self._emit("game:scan", d)

        self._thread(work)

    def game_gpu_apply(self):
        written = gamecheck.gpu_pref_apply(getattr(self, "_games", []))
        self._prefs["gpu_pref_written"] = sorted(set(self._prefs.get("gpu_pref_written", []) + written))
        settings.save(self._prefs)
        return {"ok": True, "msg": f"{len(written)} executáveis de jogos marcados para a placa dedicada. Vale da próxima vez que o jogo abrir."
                if written else "Os jogos já estavam marcados."}

    def game_gpu_add(self):
        """Escolher um .exe de jogo à mão (Riot, Xbox, jogo pirata, emulador…)."""
        picked = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=("Programas (*.exe)",)) if self._window else None
        if not picked:
            return {"ok": False, "msg": "Nenhum arquivo escolhido."}
        written = gamecheck.gpu_pref_apply([{"name": "", "exes": [picked[0]]}])
        self._prefs["gpu_pref_written"] = sorted(set(self._prefs.get("gpu_pref_written", []) + written))
        settings.save(self._prefs)
        name = os.path.basename(picked[0])
        return {"ok": True, "msg": f"{name} vai usar a placa dedicada." if written else f"{name} já tinha uma escolha de placa no Windows."}

    def game_gpu_undo(self):
        n = gamecheck.gpu_pref_undo(self._prefs.get("gpu_pref_written", []))
        self._prefs["gpu_pref_written"] = []
        settings.save(self._prefs)
        return {"ok": True, "msg": f"{n} jogos voltaram à escolha automática do Windows."}

    def game_refresh_set(self, device, hz):
        ok, msg = gamecheck.set_refresh(device, int(hz))
        return {"ok": ok, "msg": msg}

    def game_hags_set(self, on):
        denied = self._need_admin()
        if denied:
            return denied
        ok, msg = gamecheck.hags_set(bool(on))
        return {"ok": ok, "msg": msg}

    def game_mode_enable(self):
        ok, msg = gamecheck.game_mode_enable()
        return {"ok": ok, "msg": msg}

    def game_open(self, what):
        """Telas do Windows e sites de driver dos fabricantes (só os da lista)."""
        target = {"coreisolation": "windowsdefender://coreisolation", "graphics": "ms-settings:display-advancedgraphics",
                  "display": "ms-settings:display-advanced"}.get(what)
        if target:
            os.startfile(target)
            return True
        if what in [u for _, u in gamecheck._VENDOR.values()]:
            webbrowser.open(what)
            return True
        return False

    # --------------------------------------------------------------- memória
    def mem_scan(self):
        """Rápido: RAM agora (por dentro, pelo PDH), quem mais usa, programas abertos da lista e o congelar sozinho."""
        return {"ram": mem.ram_info(), "groups": mem.group_rows(self._freezer.state()),
                "detail": memwatch.breakdown(), "top": memwatch.top_ram()}

    def mem_groups(self):
        return self.mem_scan()

    def mem_alternatives(self):
        """Memória > Trocar por mais leves: programas do catálogo (alternatives.json) abertos agora ou vistos no histórico
        de uso, com a RAM e as alternativas. Não depende das recomendações estarem prontas."""
        cat = recs.load_catalog()
        live = usage.read_now(self._gm.current_game, cpu=False)["apps"]
        hist = usage.stats(self._usage.data(), time.time(), 30)["apps"] if self._prefs.get("usage_on") is True else {}
        installed = {"explorer.exe", "taskmgr.exe"}       # fazem parte do Windows
        try:
            for p in bk.list_programs():                      # o .exe do ícone costuma ser o programa principal
                ex = lastuse._icon_exe(p.icon)
                if ex:
                    installed.add(os.path.basename(ex).lower())
        except Exception:
            pass
        out = []
        for exe, c in cat.items():
            alts = c.get("alts") or []
            if not alts or (exe not in live and exe not in hist and exe not in installed):
                continue
            run = exe in live
            ram = live[exe]["ram_mb"] if run else ((hist.get(exe) or {}).get("ram_avg") or 0)
            out.append({"id": "mem:" + exe, "exe": exe, "name": c.get("name") or recs.nice(exe), "ram_mb": round(ram),
                        "running": run, "note": c.get("note") or "", "alts": alts})
        out.sort(key=lambda x: (not x["running"], -x["ram_mb"]))
        return out

    def mem_deep(self):
        """Mais lento (PowerShell): arquivo de paginação. Responde no evento mem:deep."""
        def work():
            self._emit("mem:deep", {"pagefile": mem.pagefile_info(),
                                    "mmagent": memwatch.mmagent_info() if bk.is_admin() else None,
                                    "admin": bk.is_admin()})

        self._thread(work)

    def mem_lower(self, gid, on):
        return mem.lower_group(gid, bool(on))

    def mem_freeze(self, gid, minutes):
        return self._freezer.freeze(gid, minutes)

    def mem_unfreeze(self, gid=None):
        return self._freezer.unfreeze(gid or None)

    def mem_history(self):
        """Apertos de RAM guardados pelo vigia (com o jogo e quem mais usava) e programas que só crescem."""
        return self._memwatch.report()

    def mem_history_clear(self):
        self._memwatch.clear()
        return {"ok": True, "msg": "Histórico apagado."}

    def mem_free_options(self):
        """Ações do "Liberar memória" (ordem do RAMMap), os atalhos e o liberar sozinho."""
        auto = {"on": False, "free_mb": 1024, "game_only": True, **(self._prefs.get("mem_free_auto") or {})}
        return {"actions": [{"id": a, "name": memwatch.FREE_ACTIONS[a][0], "desc": memwatch.FREE_ACTIONS[a][2]} for a in memwatch.FREE_ORDER],
                "presets": {k: list(v) for k, v in memwatch.FREE_PRESETS.items()}, "auto": auto, "admin": bk.is_admin()}

    def mem_free(self, actions):
        """Libera memória como o menu Empty do RAMMap. Responde no evento mem:freed (leva de 1 a 10 s)."""
        denied = self._need_admin()
        if denied:
            return denied

        def work():
            self._emit("mem:freed", memwatch.free_memory(list(actions or [])))

        self._thread(work)
        return {"ok": True}

    def mem_free_auto_set(self, on, free_mb=1024, game_only=True):
        if on:
            denied = self._need_admin()
            if denied:
                return denied
        self._prefs["mem_free_auto"] = {"on": bool(on), "free_mb": max(256, min(4096, int(free_mb or 1024))), "game_only": bool(game_only)}
        settings.save(self._prefs)
        return {"ok": True, "msg": "Liberar sozinho ligado." if on else "Liberar sozinho desligado."}

    def mem_mmagent_enable(self, what):
        denied = self._need_admin()
        if denied:
            return denied
        ok, msg = memwatch.mmagent_enable(what)
        return {"ok": ok, "msg": msg}

    # --------------------------------------------------------------- Modo game
    def gm_state(self):
        return self._gm.state()

    def gm_set(self, on):
        return self._gm.set_on(bool(on))

    def gm_rule(self, gid, rule):
        return self._gm.set_rule(gid, rule)

    def gm_profile(self, name):
        return self._gm.set_profile(name)

    def gm_game_profile(self, exe, name):
        return self._gm.set_game_profile(str(exe), name)

    def gm_reopen(self, ids, remember=False):
        return self._gm.reopen([str(i) for i in ids or []], bool(remember))

    def gm_reopen_pref(self, value):
        return self._gm.set_reopen(value)

    def gm_reopen_pending(self):
        return self._gm.reopen_pending()

    def _ask_reopen(self, apps):
        """O jogo fechou e há apps para reabrir: mostra a janela (mesmo da bandeja) e a pergunta."""
        self._show_window()
        self._emit("gm:reopen", {"apps": apps})

    # ---- otimizar ao abrir o jogo (autopt.py)
    def _auto_game(self, game, sound, profile):
        try:
            age = time.time() - game.get("ct", 0)
            mode = autopt.mode(self._prefs, profile, age)
            if not mode:
                return
            rows = autopt.measure(self._gm.current_game, self._prefs, self._usage.data(), sound)
            if not rows:
                return
            for r in rows:
                r["name"] = recs.nice(r["exe"])
            c = autopt.cfg(self._prefs)
            if mode == "auto":
                self._auto_apply(rows, c["allow"], use_score=True)
            else:
                shown = rows[:14]
                self._popup.show(popup.ask_page(shown, c["deny"], c["auto"]), len(shown),
                                 lambda exes, auto: self._auto_answer(shown, exes, auto))
        except Exception:
            traceback.print_exc()

    def _auto_answer(self, rows, exes, auto):
        shown = {r["exe"] for r in rows}
        exes = [e for e in exes if e in shown]
        c = autopt.cfg(self._prefs)
        # o que apareceu e ficou desmarcado deixa de estar liberado (e vem desmarcado da próxima vez)
        c["allow"] = sorted((set(c["allow"]) - shown) | set(exes))
        c["deny"] = sorted((set(c["deny"]) - shown) | (shown - set(exes)))
        c["auto"] = auto
        self._prefs["autopt"] = c
        settings.save(self._prefs)
        if exes:
            self._auto_apply(rows, exes, use_score=False)

    def _auto_apply(self, rows, exes, use_score, game=True):
        def close(e):
            if e.startswith(winclose.PREFIX):
                return winclose.close(e)
            return self._gm.close_allowed(e, recs.nice(e)) if game else self._rec_close(e)["ok"]

        done = autopt.apply(rows, set(exes), close, use_score=use_score)
        if done or not use_score:
            self._popup.show(popup.done_page(done, round(autopt.free_fraction() * 100)), len(done))

    def _auto_returned(self, exes):
        """Programas fechados que voltaram no meio do jogo: a nota deles cai (autopt.KEPT_PENALTY)."""
        c = autopt.cfg(self._prefs)
        for e in exes:
            c["kept"][e] = c["kept"].get(e, 0) + 1
        self._prefs["autopt"] = c
        settings.save(self._prefs)

    def ao_state(self):
        c = autopt.cfg(self._prefs)
        return {"auto": c["auto"], "allow": [{"exe": e, "name": recs.nice(e)} for e in c["allow"]]}

    def ao_set(self, auto):
        c = autopt.cfg(self._prefs)
        c["auto"] = bool(auto)
        self._prefs["autopt"] = c
        settings.save(self._prefs)
        return self.ao_state()

    def ao_remove(self, exe):
        c = autopt.cfg(self._prefs)
        c["allow"] = [e for e in c["allow"] if e != exe]
        self._prefs["autopt"] = c
        settings.save(self._prefs)
        return self.ao_state()

    def ao_now(self):
        """Otimizar agora, sem jogo: o mesmo pop-up, fechando de verdade (nada reabre sozinho)."""
        rows = autopt.measure(self._gm.current_game, self._prefs, self._usage.data())[:14]
        if not rows:
            self._popup.show(popup.done_page([], round(autopt.free_fraction() * 100)), 0)
            return True
        for r in rows:
            r["name"] = recs.nice(r["exe"])
        c = autopt.cfg(self._prefs)

        def answer(exes, auto):
            shown = {r["exe"] for r in rows}
            exes = [e for e in exes if e in shown]
            now = autopt.cfg(self._prefs)
            now["allow"] = sorted((set(now["allow"]) - shown) | set(exes))
            now["deny"] = sorted((set(now["deny"]) - shown) | (shown - set(exes)))
            now["auto"] = auto
            self._prefs["autopt"] = now
            settings.save(self._prefs)
            self._auto_apply(rows, exes, use_score=False, game=False)

        self._popup.show(popup.ask_page(rows, c["deny"], c["auto"], game=False), len(rows), answer)
        return True

    def gm_opt(self, key, on):
        """Extras do Modo game: "power" (energia de jogo) e "lean" (WebDark em repouso). Devolve o gm_state novo."""
        return self._gm.set_opt(key, bool(on))

    def gm_preview(self):
        return self._gm.preview()

    # ------------------------------------------------------- uso do PC e recomendações
    def _save_prefs(self):
        settings.save(self._prefs)

    def usage_state(self):
        """Estado da observação, para Configurações: ligada?, há quantos dias, o que guardei (top 10) e os limites."""
        now = time.time()
        st = usage.stats(self._usage.data(), now)
        top = sorted(st["apps"].items(), key=lambda kv: -kv[1]["fg_s"])[:10]
        return {"on": self._prefs.get("usage_on"), "running": self._usage.running, "background": bool(self._prefs.get("background")),
                "observed_days": round(st["observed_days"], 1), "active_days": st["active_days"], "size_kb": self._usage.size_kb(),
                "cfg": recs.cfg_from(self._prefs), "never": sorted(self._prefs.get("rec_never") or []),
                "top": [{"exe": e, "name": recs.nice(e), "fg_min": round(s["fg_s"] / 60), "ram_mb": round(s["ram_avg"])} for e, s in top]}

    def usage_set(self, on):
        on = bool(on)
        self._prefs["usage_on"] = on
        self._save_prefs()
        if on:
            self._usage.start()
        else:
            self._usage.stop()
        return self.usage_state()

    def usage_clear(self):
        """Apaga o histórico e as dicas já dispensadas ou avisadas. Não muda se a observação está ligada."""
        self._usage.clear()
        for k in ("rec_dismiss", "rec_notified", "rec_notify_ts"):
            self._prefs.pop(k, None)
        self._save_prefs()
        return self.usage_state()

    def usage_cfg_set(self, min_days, low_min_week):
        self._prefs["rec_cfg"] = {"min_days": min_days, "low_min_week": low_min_week}
        self._prefs["rec_cfg"] = recs.cfg_from(self._prefs)          # força os limites
        self._save_prefs()
        return self.usage_state()

    def rec_state(self):
        """As recomendações de agora. Leva uns décimos de segundo (lê os processos e a inicialização)."""
        now = time.time()
        cfg = recs.cfg_from(self._prefs)
        st = usage.stats(self._usage.data(), now)
        ok, days, left = recs.ready(st, cfg)
        out = {"on": self._prefs.get("usage_on"), "ready": ok, "observed_days": round(days, 1), "days_left": int(left) + (left % 1 > 0),
               "need_days": cfg["min_days"], "recs": [], "notify": None, "dock": self._dock_promo(now)}
        if self._prefs.get("usage_on") is not True:
            return out
        live = usage.read_now(self._gm.current_game, cpu=False)
        items = []
        try:
            for it in startup.list_startup_fast():
                items.append({"exe": recs.exe_of_command(it.command), "name": it.name, "enabled": it.enabled,
                              "admin": it.admin, "advice": it.advice})
        except Exception:
            pass
        dismissed = {k: v for k, v in (self._prefs.get("rec_dismiss") or {}).items() if v > now}
        found = recs.recommend(st, cfg, live, items, recs.load_catalog(), now, psutil.virtual_memory().total / (1024 * 1024),
                               self._prefs.get("rec_never") or [], dismissed)
        out["recs"] = found
        out["notify"] = recs.pick_notify(found, self._prefs, now)
        return out

    def _rec_close(self, exe):
        if usage.is_protected(exe):
            return {"ok": False, "msg": "Esse programa é protegido. Não vou fechar."}
        game = self._gm.current_game()
        if game and (game.get("exe") or "").lower() == exe:
            return {"ok": False, "msg": "Esse é o jogo que está aberto."}
        fg, pids, ram, protected = usage._fg_pid(), [], 0, False
        for p in psutil.process_iter(["pid", "name", "exe", "memory_info"]):
            try:
                if (p.info["name"] or "").lower() == exe:
                    pids.append(p.info["pid"])
                    ram += p.info["memory_info"].rss if p.info["memory_info"] else 0
                    protected = protected or system._is_protected(p.info["name"], p.info["exe"])
            except psutil.Error:
                pass
        if not pids:
            return {"ok": False, "msg": "Já não está aberto."}
        if fg in pids:
            return {"ok": False, "msg": "Você está usando esse programa agora. Troque de janela e tente de novo."}
        closed, errors = self._close_group(system.ProcGroup(exe, len(pids), ram, 0.0, pids, protected))
        if not closed:
            return {"ok": False, "msg": (errors or ["Não consegui fechar."])[0]}
        return {"ok": True, "msg": f"{recs.nice(exe)} fechado. Liberou cerca de {round(ram / (1024 * 1024))} MB.", "freed_mb": round(ram / (1024 * 1024))}

    def _rec_startup(self, exe, enable):
        for it in startup.list_startup_fast():
            if recs.exe_of_command(it.command) == exe and it.enabled != enable:
                if it.admin and not bk.is_admin():
                    return {"ok": False, "msg": "Esse item de inicialização precisa de administrador."}
                ok, msg = startup.set_enabled(it, enable)
                if ok:
                    return {"ok": True, "msg": f"{it.name}: {'volta a ligar' if enable else 'não liga mais'} com o Windows."
                            + ("" if enable else " Dá pra desfazer em Apps → Inicialização.")}
                return {"ok": False, "msg": msg or "Não consegui mudar."}
        return {"ok": False, "msg": "Não achei esse item na inicialização."}

    def rec_act(self, rid, action):
        """Ação de uma recomendação. rid = "tipo:programa.exe". action: close, startup_off, startup_on, dismiss, never, unnever, seen."""
        kind, _, exe = str(rid).partition(":")
        exe = exe.lower()
        if not exe or kind not in ("heavy", "startup", "forgotten", "procs", "hot", "dock"):
            return {"ok": False, "msg": "Dica desconhecida."}
        now = time.time()
        try:
            if action == "close" and kind in ("heavy", "forgotten"):       # procs não tem "fechar": perde as abas
                return self._rec_close(exe)
            if action == "startup_off" and kind == "startup":
                return self._rec_startup(exe, False)
            if action == "startup_on" and kind == "startup":
                return self._rec_startup(exe, True)
            if action == "dismiss":
                d = {k: v for k, v in (self._prefs.get("rec_dismiss") or {}).items() if v > now}
                d[f"{kind}:{exe}"] = now + recs.DISMISS_DAYS * 86400
                self._prefs["rec_dismiss"] = d
            elif action == "never":
                self._prefs["rec_never"] = sorted(set(self._prefs.get("rec_never") or []) | {exe})
            elif action == "unnever":
                self._prefs["rec_never"] = [x for x in (self._prefs.get("rec_never") or []) if x != exe]
            elif action == "seen":
                self._prefs["rec_notified"] = ([f"{kind}:{exe}"] + list(self._prefs.get("rec_notified") or []))[:50]
                self._prefs["rec_notify_ts"] = now
            else:
                return {"ok": False, "msg": "Ação desconhecida."}
        except Exception as e:
            return {"ok": False, "msg": str(e)[:200]}
        self._save_prefs()
        return {"ok": True, "msg": ""}

    def _dock_promo(self, now):
        """A dica do dock (beta). mode "new": ainda não tem. mode "adopt": o usuário já usa o dock (em outra pasta, ou o
        instalado é diferente do deste WebDark) e o WebDark pode passar a cuidar dele mantendo os ajustes."""
        if not dock.available() or not dock.win11():
            return None
        if {"lumina", "arcdock"} & {x.lower() for x in (self._prefs.get("rec_never") or [])}:
            return None
        if (self._prefs.get("rec_dismiss") or {}).get("dock:lumina", 0) > now:
            return None
        if dock.installed():
            return {"id": "dock:lumina", "mode": "adopt"} if dock.outdated() else None
        return {"id": "dock:lumina", "mode": "adopt" if dock.previous() else "new"}

    def rec_open_alt(self, exe, index):
        """Abre o site de uma alternativa leve do catálogo (nunca baixa nem instala nada)."""
        alts = (recs.load_catalog().get(str(exe).lower()) or {}).get("alts") or []
        try:
            url = alts[int(index)]["url"]
        except (IndexError, KeyError, ValueError, TypeError):
            return False
        if not str(url).startswith("https://"):
            return False
        webbrowser.open(url)
        return True

    # ------------------------------------------------------------------------------------- dock (Lumina, beta)
    def dock_state(self):
        """Instalado? Aberto? Opções do dock. Leitura rápida: serve para a tela repintar a cada abertura."""
        return dock.state()

    def dock_install(self):
        """Instala o dock que veio dentro do WebDark e abre. Sem administrador: tudo vai para a pasta do usuário."""
        ok, msg = dock.install(True)
        return {"ok": ok, "msg": msg, "state": dock.state()}

    def dock_power(self, on):
        """Liga ou desliga o dock. Desligar fecha o dock e a barra de tarefas do Windows volta."""
        ok = dock.start() if on else dock.stop()
        msg = ("Dock ligada." if ok else "O dock não abriu.") if on else ("Dock desligada. A barra do Windows voltou." if ok else "Não consegui fechar o dock.")
        return {"ok": ok, "msg": msg, "state": dock.state()}

    def dock_set(self, changes):
        """Muda opções do dock ({chave: bool}, "autostart", "effect"). Com ele aberto, fecha e abre de novo."""
        if not isinstance(changes, dict):
            return {"ok": False, "msg": "Pedido inválido.", "state": dock.state()}
        ok = dock.apply(changes)
        return {"ok": ok, "msg": "" if ok else "Não consegui aplicar. Tente de novo.", "state": dock.state()}

    def dock_adopt(self):
        """Quem já usava o dock em outra pasta: passa para o do WebDark, com os mesmos ajustes e apps fixados."""
        ok, msg = dock.adopt()
        return {"ok": ok, "msg": msg, "state": dock.state()}

    def dock_check(self):
        """Procura versão nova da dock no GitHub. -> {"ok", "new": "versão" ou "", "msg"}."""
        return dock.check_update()

    def dock_upgrade(self):
        """Baixa e instala a versão nova que dock_check achou."""
        try:
            ok = dock.maintain()
        except Exception:
            ok = False
        return {"ok": ok, "msg": "Dock atualizada." if ok else "Não consegui atualizar a dock. Tente de novo mais tarde.",
                "state": dock.state()}

    def dock_update(self):
        """Troca o dock instalado pelo que veio neste WebDark, mantendo as opções."""
        was = dock.running()
        ok, msg = dock.install(was)
        return {"ok": ok, "msg": "Dock atualizada." if ok else msg, "state": dock.state()}

    def dock_remove(self):
        ok, msg = dock.uninstall()
        return {"ok": ok, "msg": msg, "state": dock.state()}

    def mem_pagefile_auto(self):
        denied = self._need_admin()
        if denied:
            return denied
        ok, msg = mem.pagefile_auto()
        return {"ok": ok, "msg": msg}

    # --------------------------------------------------------------- limpeza
    def clean_list(self):
        def work():
            # cl:sized sai sempre (finally): a tela de espera da Limpeza só fecha com ele, mesmo se algo falhar no meio
            try:
                cleaners = bk.make_cleaners()
                self._cleaners = {c.key: c for c in cleaners}
                self._emit("cl:list", [{"key": c.key, "name": c.name, "desc": c.desc, "admin": c.admin, "default": c.default,
                                        "warn": c.warn} for c in cleaners])
                # cl:progress: item atual, pasta sendo lida e contadores. Porcentagem = itens prontos + caminhos prontos do item atual.
                n = len(cleaners)
                st = {"done": 0, "frac": 0.0, "key": "", "name": "", "path": "", "dirs": 0, "files": 0, "bytes": 0}
                last = [0.0]

                def snap():
                    return {"done": st["done"], "total": n, "pct": min(100, int((st["done"] + st["frac"]) * 100 / n)) if n else 100,
                            "key": st["key"], "name": st["name"], "path": st["path"],
                            "dirs": st["dirs"], "files": st["files"], "bytes": st["bytes"]}

                def tick(force=False):
                    now = time.monotonic()
                    if force or now - last[0] >= 0.066:          # no máximo ~15 avisos por segundo
                        last[0] = now
                        self._emit("cl:progress", snap())

                def prog(d, nf, nb, is_dir=True):
                    st["path"] = d
                    st["dirs"] += is_dir
                    st["files"] += nf
                    st["bytes"] += nb
                    tick()

                def step(k, total):
                    st["frac"] = k / total if total else 1.0
                    tick()

                for i, c in enumerate(cleaners):
                    st.update(done=i, frac=0.0, key=c.key, name=c.name, path="")
                    tick(True)
                    self._emit("cl:size", {"key": c.key, "size": bk.measure(c, progress=prog, step=step)})
                st.update(done=n, frac=0.0, key="", name="", path="")
                tick(True)
            finally:
                self._emit("cl:sized", True)

        self._thread(work)

    def clean_run(self, keys):
        def work():
            admin = bk.is_admin()
            chosen = [self._cleaners[k] for k in keys if k in self._cleaners and (admin or not self._cleaners[k].admin)]
            total = 0
            for i, c in enumerate(chosen):
                self._emit("cl:step", {"i": i, "n": len(chosen), "name": c.name})
                freed = bk.run_cleaner(c)
                total += freed
                self._emit("cl:size", {"key": c.key, "size": c.size})
                self._emit("cl:log", f"{c.name}: {bk.fmt_size(freed)}")
            bk.history_add("Limpeza", total)
            self._emit("cl:done", {"freed": total})

        self._thread(work, done=("cl:done", {"freed": 0, "error": True}))

    def extras_info(self):
        return {"hiber": bk.hiberfil_size(), "admin": bk.is_admin()}

    def hibernate_off(self):
        return bk.is_admin() and bk.hibernate_off()

    def open_cleanmgr(self):
        bk.open_windows_cleanmgr()

    def _stream(self, gen_fn, event, end_event):
        """Joga a saída de um comando longo na tela: progresso de 10 em 10% e um aviso a cada 30s."""
        stop = threading.Event()
        t0 = time.monotonic()

        def beat():
            while not stop.wait(30):
                s = int(time.monotonic() - t0)
                self._emit(event, f"ainda trabalhando… {s // 60}min{s % 60:02d}s")

        def work():
            threading.Thread(target=beat, daemon=True).start()
            last = -1
            try:
                for line in gen_fn():
                    m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", line)
                    if m:
                        bucket = int(float(m.group(1).replace(",", "."))) // 10
                        if bucket == last:
                            continue
                        last = bucket
                    self._emit(event, line)
            except Exception as e:
                self._emit(event, f"erro: {e}")
            finally:
                stop.set()
                self._emit(end_event, True)

        self._thread(work)

    def dism_cleanup(self):
        if not bk.is_admin():
            return False
        self._stream(health.dism_cleanup, "cl:log", "cl:dism_done")
        return True

    def restore_point(self):
        if not bk.is_admin():
            return {"ok": False, "msg": "Precisa de administrador."}
        ok, msg = bk.create_restore_point("WebDark")
        return {"ok": ok, "msg": msg}

    # --------------------------------------------------------- pastas / duplicados / downloads
    def _new_cancel(self, kind):
        """Uma varredura por tipo: começar outra do mesmo tipo cancela a anterior, de tipos diferentes seguem juntas."""
        self._cancels[kind].set()
        self._cancels[kind] = ev = threading.Event()
        return ev

    def dirs_scan(self, path):
        ev = self._new_cancel("dirs")

        def work():
            # dirs:progress: pasta sendo lida, contadores e porcentagem pelos itens diretos de `path` já medidos.
            # Os avisos vêm de até 8 threads: a trava junta os contadores e segura o ritmo em ~15 por segundo.
            st = {"done": 0, "total": 0, "cur": "", "dirs": 0, "files": 0, "bytes": 0}
            lock, last = threading.Lock(), [0.0]

            def tick(force=False):
                now = time.monotonic()
                if ev.is_set() or (not force and now - last[0] < 0.066):
                    return None
                last[0] = now
                return {"root": path, "path": st["cur"], "done": st["done"], "total": st["total"],
                        "pct": int(st["done"] * 100 / st["total"]) if st["total"] else 0,
                        "dirs": st["dirs"], "files": st["files"], "bytes": st["bytes"]}

            def prog(d, nf, nb, is_dir=True):
                with lock:
                    st["cur"] = d
                    st["dirs"] += is_dir
                    st["files"] += nf
                    st["bytes"] += nb
                    p = tick()
                if p:
                    self._emit("dirs:progress", p)

            def step(k, total):
                # as threads terminam fora de ordem: a contagem só anda para a frente (o 100% não volta para 98%)
                with lock:
                    st["done"], st["total"] = max(st["done"], k), total
                    p = tick(k == total)
                if p:
                    self._emit("dirs:progress", p)

            # dirs:list sai sempre (finally), mesmo se algo falhar: a tela de espera de Pastas só fecha com ele
            items = []
            try:
                items = bk.scan_children(path, ev, prog, step)
            finally:
                if not ev.is_set():
                    self._emit("dirs:list", {"path": path, "items": [{"name": n, "path": p, "size": s, "dir": d}
                                                                      for n, p, s, d in items[:300]]})

        self._thread(work)

    def dups_scan(self, where, min_mb):
        ev = self._new_cancel("dups")

        def work():
            roots = bk.user_folders() if where == "mine" else [where]
            tick = self._throttled("dups:progress")
            groups = bk.find_duplicates(roots, int(min_mb) * 1024 * 1024, ev, lambda t: tick(t))
            if ev.is_set():
                return
            out, self._dups = [], {}
            for i, g in enumerate(groups[:200]):
                files = sorted(g["files"], key=lambda f: ("\\downloads\\" in f[0].lower(), f[1]))
                self._dups[i] = [f[0] for f in files]
                out.append({"id": i, "size": g["size"], "files": [{"path": p, "date": time.strftime("%d/%m/%Y", time.localtime(mt))}
                                                                   for p, mt in files]})
            self._emit("dups:done", {"groups": out, "total": len(groups)})

        self._thread(work, done=("dups:done", {"groups": [], "total": 0, "error": True}))

    def dups_trash(self, paths):
        """Manda cópias para a lixeira, mas nunca todas as cópias de um mesmo grupo."""
        asked = set(paths)
        for gid, files in self._dups.items():
            if files and all(f in asked for f in files):
                return {"done": [], "failed": [{"path": files[0], "err": "Isso apagaria todas as cópias de um arquivo."}], "freed": 0}
        known = {f for files in self._dups.values() for f in files}
        done, failed, freed = [], [], 0
        for p in paths:
            if p not in known:
                failed.append({"path": p, "err": "Esse arquivo não veio da busca."})
                continue
            try:
                size = os.path.getsize(p)
                bk.send_to_trash(p)
                done.append(p)
                freed += size
            except Exception as e:
                failed.append({"path": p, "err": str(e)})
        bk.history_add("Duplicados", freed)
        return {"done": done, "failed": failed, "freed": freed}

    def dl_scan(self, days):
        ev = self._new_cancel("dl")

        def work():
            base = system.downloads_dir()
            rows = []
            tick = self._throttled("dl:progress")
            found = system.old_downloads(int(days), ev, top=200, progress=lambda n, k, d: tick({"dirs": n, "found": k, "dir": d}))
            if not ev.is_set():
                self._emit("dl:progress", {"risk": len(found)})          # lista pronta: agora o risco de cada arquivo
            for i, (size, p) in enumerate(found):
                r = risk.assess(p)
                self._found[p] = r.level
                rows.append({"id": i, "path": p, "rel": os.path.relpath(p, base), "size": size, "level": r.level,
                             "label": risk.LABEL[r.level], "reason": r.text})
            if not ev.is_set():
                self._emit("dl:done", rows)

        self._thread(work, done=("dl:done", []))

    # --------------------------------------------------------------- bloatware
    def bloat_scan(self):
        def work():
            items = bk.list_appx()
            self._appx = {str(i): it for i, it in enumerate(items)}
            self._emit("bloat:list", [{"id": str(i), "name": it.name, "friendly": it.friendly, "desc": it.desc, "level": it.level}
                                      for i, it in enumerate(items)])

        self._thread(work, done=("bloat:list", []))

    def bloat_remove(self, ids):
        chosen = [self._appx[i] for i in ids if i in self._appx]
        # guarda o que foi pedido para remover: sem isso não há como saber o que trazer de volta
        new = [{"name": a.name, "full": a.full, "at": int(time.time())} for a in chosen]
        tweakstore.add_to_list("removed_apps", new, 200)

        def work():
            admin = bk.is_admin()
            if admin:
                self._emit("bloat:log", "Criando ponto de restauração antes…")
                self._emit("bloat:log", "   " + bk.create_restore_point("WebDark - antes de remover apps")[1])
            else:
                self._emit("bloat:log", "Sem admin: sem ponto de restauração (os apps voltam pela Store).")
            ok = 0
            try:
                for line in bk.remove_appx(chosen, admin):
                    if line.startswith("OK|"):
                        ok += 1
                        self._emit("bloat:log", "removido: " + line[3:])
                    elif line.startswith("FAIL|"):
                        self._emit("bloat:log", "falhou: " + line[5:])
            finally:                                   # a tela espera este aviso, mesmo que pare no meio
                self._emit("bloat:done", ok)

        self._thread(work)

    # ------------------------------------------------------------- programas
    def progs_scan(self):
        def work():
            progs = bk.list_programs()
            self._progs = {k: v for k, v in self._progs.items() if k.startswith("u")}   # mantém os da aba Sem uso
            self._progs.update({str(i): p for i, p in enumerate(progs)})
            self._emit("progs:list", [{"id": str(i), "name": p.name, "publisher": p.publisher, "size": p.size, "suspect": p.suspect}
                                      for i, p in enumerate(progs)])

        self._thread(work, done=("progs:list", []))

    def progs_idle_scan(self):
        """Apps > Sem uso: programas instalados que você não abre há muito tempo (lastuse.py). Responde em idle:list (dono: aba idleapps)."""
        def work():
            bk.low_priority()
            self._emit("idle:stage", "list")
            progs = bk.list_programs()
            self._emit("idle:stage", "usage")
            lf = self._usage.data().get("last_focus") or {}
            r = lastuse.scan(progs, lf)
            rows = []
            for it in r["items"]:
                days, inst = it["days"], it["installed_days"]
                if days is not None and days < lastuse.IDLE_DAYS:
                    continue
                if days is None and inst is not None and inst < lastuse.IDLE_DAYS:
                    continue                                   # instalado há pouco e ainda não vi abrir: cedo para dizer
                p = progs[it["i"]]
                pid = f"u{it['i']}"
                self._progs[pid] = p                           # prog_uninstall usa o mesmo mapa da aba Programas instalados
                rows.append({"id": pid, "name": p.name, "publisher": p.publisher, "size": p.size, "days": days, "installed_days": inst})
            rows.sort(key=lambda x: (x["days"] is None, -(x["days"] or 0), -x["size"]))
            self._emit("idle:list", {"items": rows, "prefetch": r["prefetch"], "limit": lastuse.IDLE_DAYS,
                                      "observing": self._prefs.get("usage_on") is True})

        self._thread(work, done=("idle:list", {"items": [], "error": True}))

    def prog_uninstall(self, pid):
        p = self._progs.get(pid)
        if p is None:
            return False
        return bool(bk.run_uninstaller(p.uninstall))

    def progs_uninstall_many(self, ids, mode):
        """Desinstala vários. mode: "auto" (juntos, mas os instaladores MSI entram em fila), "queue" (um de cada vez)
        ou "together" (todos abertos de uma vez). Cada desinstalador mostra a própria janela pra você confirmar."""
        items = [self._progs[i] for i in ids if i in self._progs]
        if not items or self._uq_busy:
            return False
        self._uq_busy = True
        self._uq_skip.clear()
        self._uq_cancel.clear()
        is_msi = lambda p: "msiexec" in p.uninstall.lower()
        if mode == "queue":
            par, seq = [], items
        elif mode == "together":
            par, seq = items, []
        else:
            par, seq = [p for p in items if not is_msi(p)], [p for p in items if is_msi(p)]

        def work():
            res = {"removed": 0, "kept": 0, "skipped": 0, "failed": 0, "opened": 0, "cancelled": 0}
            total = len(items)
            try:
                for n, p in enumerate(par):
                    if self._uq_cancel.is_set():
                        break
                    self._emit("progs:q", {"i": n, "n": total, "name": p.name, "wait": False})
                    if bk.run_uninstaller(p.uninstall):
                        res["opened"] += 1
                    else:
                        res["failed"] += 1
                    time.sleep(0.8)
                for n, p in enumerate(seq, start=len(par)):
                    if self._uq_cancel.is_set():
                        break
                    self._emit("progs:q", {"i": n, "n": total, "name": p.name, "wait": True})
                    res[bk.uninstall_and_wait(p.uninstall, p.regkey, self._uq_skip, self._uq_cancel)] += 1
            finally:
                self._uq_busy = False
            self._emit("progs:qdone", res)

        self._thread(work)
        return True

    def progs_queue_skip(self):
        self._uq_skip.set()

    def progs_queue_stop(self):
        self._uq_cancel.set()

    # ----------------------------------------------------------- inicialização
    def start_scan(self):
        def work():
            items = startup.list_startup(lambda k: self._emit("start:stage", k))
            self._starts = {str(i): it for i, it in enumerate(items)}
            self._emit("start:list", [{"id": str(i), "kind": it.kind, "name": it.name, "command": it.command, "where": it.where,
                                       "enabled": it.enabled, "advice": it.advice, "note": it.note, "admin": it.admin}
                                      for i, it in enumerate(items)])

        self._thread(work, done=("start:list", []))

    def start_boot_times(self):
        """Inicialização > "Tempo para ligar": os últimos boots medidos pelo Windows e quem atrasou o último (boottime.py).
        Só leitura, sob pedido. Responde em start:boot."""
        def work():
            self._emit("start:boot", {**boottime.read(), "admin": bk.is_admin()})

        self._thread(work, done=("start:boot", {"ok": False, "boots": [], "slow": [], "msg": "Não consegui ler o tempo de boot."}))

    def start_set(self, sid, on):
        it = self._starts.get(sid)
        if it is None:
            return {"ok": False, "msg": "Item não encontrado."}
        if it.admin and not bk.is_admin():
            return {"ok": False, "msg": "Esse item precisa de administrador."}
        try:
            ok, msg = startup.set_enabled(it, bool(on))
        except Exception as e:
            ok, msg = False, str(e)
        if ok:
            it.enabled = bool(on)
        return {"ok": ok, "msg": msg}

    def start_disable_recommended(self):
        def work():
            targets = [(k, it) for k, it in self._starts.items()
                       if it.advice == "off" and it.enabled and (bk.is_admin() or not it.admin)]
            failed = []
            for k, it in targets:
                try:
                    ok, _ = startup.set_enabled(it, False)
                except Exception:
                    ok = False
                if ok:
                    it.enabled = False
                else:
                    failed.append(it.name)
            self._emit("start:bulk", {"done": len(targets) - len(failed), "failed": failed})

        self._thread(work)

    # -------------------------------------------------------------- processos
    def proc_list(self):
        groups = system.process_groups()
        self._procs = {g.name.lower(): g for g in groups}
        vm = psutil.virtual_memory()
        return {"rows": [{"key": g.name.lower(), "name": g.name, "count": g.count, "ram": g.ram, "cpu": round(g.cpu, 1),
                          "protected": g.protected} for g in groups],
                "ram_pct": vm.percent, "ram_used": vm.used, "ram_total": vm.total, "cpu_total": self._cpu_now()}

    def bg_list(self):
        """Programas escondidos pesando agora, para o cartão "Dá para fechar" da tela Processos. Leva 1 s."""
        rows = usage.closable_now(self._gm.current_game, self._prefs.get("rec_never") or [])[:6]
        self._bg = {r["exe"] for r in rows}
        return {"rows": [{"exe": r["exe"], "name": recs.nice(r["exe"]), "count": r["count"], "ram": int(r["ram_mb"] * 1024 * 1024),
                          "cpu": round(r["cpu"], 1), "gpu": round(r["gpu"])} for r in rows]}

    def bg_close(self, exe):
        if exe not in getattr(self, "_bg", ()):                 # só o que o cartão mostrou
            return {"ok": False, "msg": "Atualize a lista e tente de novo."}
        return self._rec_close(exe)

    def proc_close(self, key):
        g = self._procs.get(key)
        if g is None:
            return {"closed": 0, "errors": ["Programa não encontrado."]}
        closed, errors = self._close_group(g)
        return {"closed": closed, "errors": errors}

    def _close_group(self, g):
        """Fechar de novo, em até um minuto, um programa que ficou aberto depois do pedido encerra à força."""
        key, now = g.name.lower(), time.monotonic()
        asked = self._asked.pop(key, None)
        force = asked is not None and now - asked < 60
        closed, errors = system.close_group(g, force=force)
        if errors and not force:
            self._asked[key] = time.monotonic()
        return closed, errors

    # --------------------------------------------------------- arquivos grandes
    def scan_files(self, root, min_mb):
        ev = self._new_cancel("files")

        def work():
            tick = self._throttled("scan:progress")
            res = bk.find_big_files(root, int(min_mb) * 1024 * 1024, ev, lambda n, d: tick({"n": n, "dir": d}))
            if ev.is_set():
                return
            self._emit("scan:progress", {"n": -1})                 # -1 = avaliando o risco
            rows, found = [], {}
            for i, (size, p) in enumerate(res):
                r = risk.assess(p)
                found[p] = r.level
                rows.append({"id": i, "path": p, "size": size, "level": r.level, "label": risk.LABEL[r.level],
                             "reason": r.text, "in_use": r.in_use})
            self._found.update(found)
            self._emit("scan:done", rows)

        self._thread(work, done=("scan:done", []))

    def cancel_scan(self):
        for e in self._cancels.values():
            e.set()

    def trash(self, paths):
        """Manda para a lixeira. Só aceita caminhos da última busca e nunca os marcados NÃO APAGUE."""
        done, failed, freed = [], [], 0
        for p in paths:
            if p not in self._found:
                failed.append({"path": p, "err": "Esse arquivo não veio da busca."})
                continue
            if risk.assess(p).level == risk.DANGER:
                failed.append({"path": p, "err": "Arquivo protegido (NÃO APAGUE)."})
                continue
            try:
                size = os.path.getsize(p)
                bk.send_to_trash(p)
                done.append(p)
                freed += size
            except Exception as e:
                failed.append({"path": p, "err": str(e)})
        bk.history_add("Arquivos grandes", freed)
        return {"done": done, "failed": failed, "freed": freed}
