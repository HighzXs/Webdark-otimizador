"""Otimizar ao abrir o jogo: fecha os programas que você liberou, do que mais vale para o que menos vale, até sobrar
20% de RAM. Quem fecha e reabre é o gamequiet.Quiet (o mesmo registro do Modo game, então sobrevive a um travamento).

Preferências (chave "autopt"): {"auto": bool, "allow": [exe], "kept": {exe: n}}. `kept` é o que o WebDark aprende
com você: cada vez que um programa fechado volta no meio do jogo, a nota dele cai.
"""
import time

import psutil

import modelo
import usage

FREE_TARGET = 0.20
ASK_WINDOW = 120.0        # o pop-up só aparece com o jogo aberto há menos que isso
THRESHOLD = 0.5
KEPT_PENALTY = 0.25


def cfg(prefs):
    c = prefs.get("autopt") or {}
    return {"auto": c.get("auto") is True, "allow": [x for x in c.get("allow") or [] if isinstance(x, str)],
            "kept": {k: v for k, v in (c.get("kept") or {}).items() if isinstance(v, int)}}


def mode(prefs, profile, age):
    """O que fazer quando o jogo abre: "auto" (fecha sem perguntar), "ask" (pop-up) ou None."""
    c = cfg(prefs)
    if (c["auto"] or profile == "agressivo") and c["allow"]:
        return "auto"
    return "ask" if age < ASK_WINDOW else None


def signals(row, ram_used, cpu_total, stats, now):
    s = stats.get(row["exe"]) or {}
    last = s.get("last_focus") or 0.0
    return {"ram_used": ram_used, "cpu_total": cpu_total, "ram_mb": row["ram_mb"], "cpu": row["cpu"], "gpu": row["gpu"],
            "idle_min": (now - last) / 60 if last else 180.0, "week_min": (s.get("fg_s") or 0.0) / 60}


def rank(rows, ram_used, cpu_total, stats, kept, now, score=modelo.score):
    """rows (usage.closable_now) com "score" posto, do que mais vale fechar para o que menos vale."""
    for r in rows:
        r["score"] = score(signals(r, ram_used, cpu_total, stats, now)) - KEPT_PENALTY * kept.get(r["exe"], 0)
    return sorted(rows, key=lambda r: (-r["score"], -r["ram_mb"]))


def free_fraction():
    vm = psutil.virtual_memory()
    return vm.available / vm.total if vm.total else 1.0


def apply(ranked, exes, close, free=free_fraction, use_score=True, settle=1.0):
    """Fecha um por um os de `exes` até chegar à folga. `close(exe)` -> True se fechou.
    use_score=False: você clicou em "Otimizar" (a escolha é sua, o modelo só ordena). A folga de 20% vale nos dois.
    -> [rows fechados]. Sempre termina: cada programa é tentado uma vez."""
    done = []
    for r in ranked:
        if r["exe"] not in exes or (use_score and r["score"] < THRESHOLD):
            continue
        if free() >= FREE_TARGET:
            break
        if close(r["exe"]):
            done.append(r)
            if settle:
                time.sleep(settle)               # o Windows leva um instante para devolver a memória
    return done


def measure(game_fn, prefs, usage_data, sound=()):
    """Candidatos de agora, já ordenados. `sound` = PIDs com som ou microfone (ficam de fora)."""
    rows = usage.closable_now(game_fn, prefs.get("rec_never") or [], silent=sound)
    now = time.time()
    try:
        stats = usage.stats(usage_data, now)["apps"]
    except Exception:
        stats = {}
    return rank(rows, 1.0 - free_fraction(), psutil.cpu_percent(0.2) / 100, stats, cfg(prefs)["kept"], now)
