"""Recomendações: transforma o histórico de uso (usage.py) em dicas do que dá pra melhorar.

Quatro tipos:
  heavy      programa que pesa enquanto você joga (RAM/CPU) -> fechar ou trocar por um mais leve
  startup    abre com o Windows mas quase nunca fica em foco -> tirar da inicialização
  forgotten  aberto há horas, sem você olhar, gastando RAM -> fechar
  procs      muitos processos do mesmo programa (navegador) -> fechar abas ou trocar
  hot        o PC esquenta demais enquanto você joga (temperatura do histórico) -> ver Saúde > Temperatura

As alternativas leves vêm de `alternatives.json` (catálogo curado, ao lado do programa). Sem o arquivo, não há alternativas.
Funções puras: recebem os números prontos e devolvem a lista; quem lê o PC é a Api (webapi.py).
"""
import json
import os
import re
import sys

import mem
import usage

DEFAULT_CFG = {"min_days": 7, "low_min_week": 10}
DISMISS_DAYS = 14
HOT_CPU, HOT_GPU = 90, 85           # pico nas partidas (°C) a partir do qual vale avisar
NOTIFY_GAP = 24 * 3600
MAX_RECS = 6

# Programas que ficam abertos de propósito (música, chamada, loja de jogos): não dá "esquecido" neles.
BACKGROUND_OK = {"spotify.exe", "discord.exe", "steam.exe", "steamwebhelper.exe", "teams.exe", "ms-teams.exe", "whatsapp.exe",
                 "telegram.exe", "slack.exe", "onedrive.exe", "dropbox.exe", "googledrivefs.exe", "obs64.exe", "obs32.exe"}
# Linhas de inicialização que só chamam outro programa: não dá pra saber qual é.
GENERIC_HOSTS = {"cmd.exe", "powershell.exe", "pwsh.exe", "rundll32.exe", "wscript.exe", "cscript.exe", "mshta.exe",
                 "conhost.exe", "regsvr32.exe", "msiexec.exe", "schtasks.exe"}

NICE = {gid_exe: g[0] for gid, g in mem.GROUPS.items() for gid_exe in g[2]}
NICE.update({"janela:explorer": "Janelas do Explorador de Arquivos", "janela:config": "Configurações do Windows",
             "janela:tarefas": "Gerenciador de Tarefas", "kpm.exe": "Kaspersky Password Manager", "steamwebhelper.exe": "Steam", "teams.exe": "Microsoft Teams", "ms-teams.exe": "Microsoft Teams",
             "whatsapp.exe": "WhatsApp", "telegram.exe": "Telegram", "slack.exe": "Slack", "onedrive.exe": "OneDrive",
             "epicgameslauncher.exe": "Epic Games Launcher", "battle.net.exe": "Battle.net", "zoom.exe": "Zoom",
             "msedgewebview2.exe": "Edge WebView", "code.exe": "VS Code", "opera.exe": "Opera / Opera GX",
             "adobedesktopservice.exe": "Adobe Desktop Service", "lumina": "Dock (Lumina)", "creative cloud.exe": "Adobe Creative Cloud"})


def nice(exe):
    if exe in NICE:
        return NICE[exe]
    stem = re.sub(r"[-_]+", " ", exe[:-4] if exe.endswith(".exe") else exe).strip()
    return stem[:1].upper() + stem[1:]


def cfg_from(prefs):
    c = dict(DEFAULT_CFG)
    try:
        raw = prefs.get("rec_cfg") or {}
        c["min_days"] = max(3, min(30, int(raw.get("min_days", c["min_days"]))))
        c["low_min_week"] = max(1, min(120, int(raw.get("low_min_week", c["low_min_week"]))))
    except (TypeError, ValueError):
        pass
    return c


def exe_of_command(cmd):
    """Nome do .exe numa linha de inicialização (com ou sem aspas), em minúsculas; "" se não achar."""
    s = (cmd or "").strip()
    if s.startswith('"'):
        end = s.find('"', 1)
        path = s[1:end] if end > 0 else s[1:]
    else:
        m = re.match(r"(.+?\.exe)", s, re.I)
        path = m.group(1) if m else ""
    base = os.path.basename(path.replace("/", "\\")).lower()
    return base if base.endswith(".exe") and base not in GENERIC_HOSTS else ""


# ------------------------------------------------------------------------- catálogo (fase 2)
def _catalog_path():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "alternatives.json")


def load_catalog():
    """{exe: {"name", "alts": [{"name", "url", "badge", "why", "how"}]}}; vazio se o arquivo não existe."""
    try:
        with open(_catalog_path(), encoding="utf-8") as f:
            d = json.load(f)
        return {str(k).lower(): v for k, v in (d.get("apps") or {}).items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}


# ------------------------------------------------------------------------------- motor
def ready(st, cfg):
    """O histórico já dá pra recomendar "pouco uso"? -> (pronto, dias observados, dias que faltam)"""
    need = cfg["min_days"]
    days = st["observed_days"]
    ok = days >= need and st["active_days"] >= max(2, need // 2)
    return ok, days, max(0, need - days)


def _mb(x):
    return f"{x / 1024:.1f} GB" if x >= 1024 else f"{round(x)} MB"


def _hours(h):
    return f"{int(h)} h" if h >= 2 else "mais de 1 h"


def recommend(st, cfg, live, startup, catalog, now, total_mb, never=(), dismissed=None):
    """-> lista de recomendações, as que mais tiram RAM primeiro.
    st: usage.stats(...)  live: usage.read_now(...)  startup: [{"exe", "name", "enabled", "admin", "advice", "ref"}]"""
    never, dismissed = {n.lower() for n in never}, dismissed or {}
    out = []

    def skip(exe):
        return exe in never or usage.is_protected(exe)

    def add(kind, exe, title, text, ram, actions, extra=None):
        rid = f"{kind}:{exe}"
        if dismissed.get(rid, 0) > now:
            return
        cat = catalog.get(exe) or {}
        alts = cat.get("alts") or [] if kind in ("heavy", "forgotten", "procs") else []
        r = {"id": rid, "kind": kind, "exe": exe, "name": cat.get("name") or nice(exe), "title": title, "text": text,
             "ram_mb": round(ram), "actions": actions, "alts": alts, "running": exe in live["apps"],
             "tip": (cat.get("note") or "") if kind != "startup" else ""}
        r.update(extra or {})
        out.append(r)

    heavy_ram = max(400.0, total_mb * 0.04)
    # 1) pesado enquanto joga
    for exe, s in st["apps"].items():
        if skip(exe) or s["g_s"] < 600:                       # menos de 10 min jogando: pouco dado
            continue
        if s["gfg_s"] >= 120 or s["gfg_s"] / s["g_s"] > 0.25:   # é o jogo (ou algo que você usa jogando)
            continue
        if s["g_ram_avg"] >= heavy_ram or s["g_cpu_avg"] >= 6:
            what = f"{_mb(s['g_ram_avg'])} de RAM" + (f" e {s['g_cpu_avg']:.0f}% da CPU" if s["g_cpu_avg"] >= 3 else "")
            act = ["close"] if exe in live["apps"] and exe != live["fg"] else []
            hot = ""
            if s.get("temp_avg") and s["g_cpu_avg"] >= 6 and (st.get("temp") or {}).get("g_cpu_max", 0) >= HOT_CPU - 5:
                hot = f" Com ele aberto, a CPU fica em média a {s['temp_avg']:.0f} °C: menos trabalho também é menos calor."
            add("heavy", exe, f"{nice(exe)} pesa enquanto você joga",
                f"Nas suas partidas, o {nice(exe)} fica com {what}. Isso é memória e processador que o jogo não usa. "
                "Fechar antes de jogar ajuda mais que qualquer ajuste." + hot, s["g_ram_avg"], act + ["alt", "dismiss", "never"])

    # 2) aberto e esquecido
    obs_s = st["observed_days"] * 86400
    for exe, a in live["apps"].items():
        if skip(exe) or exe in BACKGROUND_OK or exe == live["fg"] or live["gaming"] and exe == live.get("game_exe"):
            continue
        if a["ram_mb"] < max(300.0, total_mb * 0.03):
            continue
        age_h = (now - a["since"]) / 3600 if a["since"] else 0
        lf = (st["apps"].get(exe) or {}).get("last_focus") or 0
        idle_h = (now - lf) / 3600 if lf else obs_s / 3600           # nunca em foco desde que comecei a observar
        if age_h >= 4 and idle_h >= 4 and obs_s >= 4 * 3600:
            seen = (f"você não olha para ele há {_hours(idle_h)}" if lf else "não vi você usar desde que comecei a observar")
            add("forgotten", exe, f"{nice(exe)} aberto sem uso",
                f"Está aberto há {_hours(age_h)} e {seen}. Gasta {_mb(a['ram_mb'])} de RAM à toa.",
                a["ram_mb"], ["close", "alt", "dismiss", "never"], {"age_h": round(age_h, 1), "idle_h": round(idle_h, 1)})

    # 3) muitos processos do mesmo programa
    for exe, a in live["apps"].items():
        if skip(exe) or a["n"] < 25 or a["ram_mb"] < 1500:
            continue
        add("procs", exe, f"{nice(exe)} está com {a['n']} processos",
            f"São {_mb(a['ram_mb'])} de RAM. Feche as abas e janelas que você não usa. Fechar o programa inteiro perde o que está aberto, "
            "por isso não ofereço esse botão.", a["ram_mb"], ["alt", "dismiss", "never"], {"procs": a["n"]})

    # 4) esquenta demais jogando (precisa de pelo menos 30 min de partida com leitura)
    t = st.get("temp") or {}
    gc, gg = t.get("g_cpu_max") or 0, t.get("g_gpu_max") or 0
    if (gc >= HOT_CPU or gg >= HOT_GPU) and "_pc" not in never and dismissed.get("hot:_pc", 0) <= now:
        parts = ([f"a CPU chegou a {gc:.0f} °C (média {t['g_cpu_avg']:.0f} °C)"] if gc >= HOT_CPU and t.get("g_cpu_avg") else []) +                 ([f"a placa de vídeo chegou a {gg:.0f} °C (média {t['g_gpu_avg']:.0f} °C)"] if gg >= HOT_GPU and t.get("g_gpu_avg") else [])
        if parts:
            out.append({"id": "hot:_pc", "kind": "hot", "exe": "_pc", "name": "PC", "title": "Seu PC esquenta muito enquanto você joga",
                        "text": "Nos últimos 7 dias, " + " e ".join(parts) + ". Quente assim o processador baixa o clock e o jogo "
                        "perde FPS. Limpar a poeira e deixar o ar circular ajuda; o vigia de temperatura segura o pico.",
                        "ram_mb": 0, "actions": ["thermal", "dismiss"], "alts": [], "running": False, "tip": ""})

    # 5) inicialização com pouco uso
    ok, _days, _left = ready(st, cfg)
    if ok:
        for it in startup:
            exe = it["exe"]
            if not exe or not it["enabled"] or it["advice"] == "keep" or skip(exe):
                continue
            s = st["apps"].get(exe) or {}
            fg_min = s.get("fg_s", 0) / 60
            if fg_min >= cfg["low_min_week"]:
                continue
            seen = bool(s)
            txt = (f"Abre com o Windows, mas nos últimos 7 dias ficou {'só ' + str(round(fg_min)) + ' min' if fg_min >= 1 else 'menos de 1 min'} na sua frente."
                   if seen else "Abre com o Windows, mas não vi você usar nos últimos 7 dias.")
            add("startup", exe, f"{nice(exe)} liga com o Windows e quase não é usado", txt + " Tirar da inicialização deixa o PC ligar mais rápido; "
                "você ainda abre o programa quando quiser.", 100 + s.get("ram_avg", 0), ["startup_off", "dismiss", "never"],
                {"admin": bool(it["admin"]), "startup_name": it["name"]})

    out.sort(key=lambda r: (r["kind"] != "hot", -r["ram_mb"]))
    return out[:MAX_RECS]


def pick_notify(recs, prefs, now):
    """A recomendação que merece um aviso pequeno agora (no máximo 1 por dia), ou None."""
    if now - float(prefs.get("rec_notify_ts") or 0) < NOTIFY_GAP:
        return None
    done = set(prefs.get("rec_notified") or [])
    for r in recs:
        if r["id"] not in done and r["ram_mb"] >= 300:
            return {"id": r["id"], "title": r["title"], "ram_mb": r["ram_mb"]}
    return None
