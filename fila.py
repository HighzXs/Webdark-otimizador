"""Início: a fila do que fazer e os 4 cartões. Funções puras em cima do que já foi lido (quem lê é Api.home_state).

Ordem da fila: problemas primeiro (do mais grave ao menos), depois fechar programas, limpar o disco e tirar da
inicialização. O passo dos ajustes sem risco é montado na tela (web/pages.js), que já tem o estado deles.
"""
from collections import Counter

import limite

SNOOZE_DAYS = 7          # "Agora não" esconde o passo por este tempo
MIN_CLOSE_MB = 300       # fechar programas: só vale mostrar a partir daqui
MIN_JUNK = 200 * 1024 ** 2
LOW_DISK = 0.20          # fração livre do disco do Windows: com 80% ocupado já avisa
HOT_CPU, HOT_GPU = 90, 85
HEAT_KEEP = 3 * 86400    # o aviso de calor fica este tempo depois da última vez
SLOW_BOOT_S = 90
UPTIME_DAYS = 14
WEEK = 7 * 86400
UNKNOWN = "Não deu para saber"


def size(n):
    return f"{n / 1024 ** 3:.1f} GB".replace(".", ",") if n >= 1024 ** 3 else f"{round(n / 1024 ** 2)} MB"


def stutter(events, now):
    """events: travadas report -> {"week": quantas em 7 dias, "cause": a causa mais comum ou None}."""
    week = [e for e in events if e.get("t", 0) >= now - WEEK]
    causes = Counter(e.get("cause") for e in week if e.get("cause") and e.get("cause") != UNKNOWN)
    return {"week": len(week), "cause": causes.most_common(1)[0][0] if causes else None}


def _hot(heat, now):
    """heat: travadas.Detector.heat() (média de 5 minutos acima do limite)."""
    return bool(heat) and now - heat.get("t", 0) <= HEAT_KEEP


def _low_disk(drive):
    return bool(drive and drive.get("total") and drive["free"] / drive["total"] <= LOW_DISK)


def _limited(limit):
    """True/False se o PC está segurando o processador agora; None sem leitura."""
    pct = (limit or {}).get("now")
    return None if pct is None else pct < limite.NOW_PCT


def _plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


def steps(f, snoozed=None, now=0.0):
    """f: {"stutter", "limit", "temp", "heat", "disks", "drive", "reboot", "uptime", "boot", "close", "junk", "startup"}
    (o que ainda não foi lido vem None). snoozed: {id: até quando}. -> lista de passos, já na ordem."""
    out = []

    def add(rank, sid, kind, title, text, btn="", **extra):
        out.append(dict(id=sid, kind=kind, title=title, text=text, btn=btn, _rank=rank, **extra))

    drive, low = f.get("drive"), _low_disk(f.get("drive"))
    for d in f.get("disks") or []:
        if d.get("level") in ("bad", "care"):
            add(0 if d["level"] == "bad" else 4, f"disk:{d['name']}", "problem", f"Atenção com o disco {d['name']}",
                d.get("headline") or "", "Ver o disco", go=["protect", "health"])

    st = f.get("stutter") or {}
    if st.get("week"):
        why = f" A causa mais comum: {st['cause'].lower()}." if st.get("cause") else ""
        add(2, "stutter", "problem", f"O PC travou {_plural(st['week'], 'vez', 'vezes')} nesta semana",
            "Veja o que o PC fazia em cada uma e o que resolve." + why, "Ver travadas", go=["protect", "travadas"])

    lim = f.get("limit") or {}
    tip = " Costuma ser calor ou falta de energia: limpe a ventoinha, use o carregador e teste o plano Equilibrado."
    if _limited(lim):
        add(2.5, "limit", "problem", "O PC está segurando o processador agora",
            f"A velocidade está limitada a {lim['now']:.0f}%." + tip, "Ver temperatura", go=["protect", "security"])
    elif lim.get("count"):
        add(2.5, "limit", "problem", "O PC segurou o processador nesta semana",
            f"O Windows anotou isso em {lim['last']}, por um bom tempo." + tip, "Ver temperatura", go=["protect", "security"])

    heat = f.get("heat") or {}
    if _hot(heat, now):
        part = f"processador em {heat['cpu']}" if heat.get("cpu") else f"placa de vídeo em {heat['gpu']}"
        add(3, "hot", "problem", "O PC está esquentando demais",
            f"Vi o {part} °C de média por 5 minutos. Quente assim ele perde desempenho.", "Ver temperatura",
            go=["protect", "security"])

    if f.get("reboot"):
        add(5, "reboot", "problem", "Reinicie o PC", "O Windows está esperando reiniciar para terminar uma atualização. "
            "Salve o que estiver aberto e reinicie pelo menu Iniciar.")
    elif (f.get("uptime") or 0) > UPTIME_DAYS:
        add(5, "reboot", "problem", "Reinicie o PC", f"Ele está ligado há {f['uptime']:.0f} dias. Reiniciar devolve desempenho. "
            "Salve o que estiver aberto e reinicie pelo menu Iniciar.")

    boot = f.get("boot") or {}
    if (boot.get("s") or 0) > SLOW_BOOT_S:
        who = f" Quem mais atrasou: {boot['slow']}." if boot.get("slow") else ""
        add(6, "boot", "problem", f"O PC demora {boot['s']:.0f} s para ligar", "Medido pelo próprio Windows." + who,
            "Ver o que atrasa", go=["apps", "start"])

    apps = f.get("close") or []
    marked = [a for a in apps if a.get("checked")]
    mb, mb_all = sum(a["ram_mb"] for a in marked), sum(a["ram_mb"] for a in apps)
    if mb >= MIN_CLOSE_MB:
        add(10, "close", "close", f"Fechar {_plural(len(marked), 'programa', 'programas')}",
            f"Estão abertos sem você ver e ocupam {size(mb * 1024 ** 2)} de memória.", "Fechar", items=apps)
    elif mb_all >= MIN_CLOSE_MB:          # só os pesados que podem ter janela aberta: o usuário marca
        add(10, "close", "close", f"{_plural(len(apps), 'programa pesado', 'programas pesados')} aberto{'s' if len(apps) > 1 else ''}",
            f"Ocupam {size(mb_all * 1024 ** 2)} de memória. Veja se algum pode fechar.", "Ver", items=apps)

    junk = f.get("junk") or []
    total = sum(j["size"] for j in junk)
    if total >= MIN_JUNK:
        title = f"Liberar {size(total)} no disco"
        if low:
            add(1, "clean", "clean", title, f"O disco do Windows está muito cheio (só {size(drive['free'])} livres) e isso pesa no desempenho.", "Limpar", items=junk)
        else:
            add(11, "clean", "clean", title, "Arquivos temporários, lixeira e sobras que dá para apagar.", "Limpar", items=junk)
    elif low:
        add(1, "full", "problem", "O disco do Windows está muito cheio", f"Só {size(drive['free'])} livres, e isso pesa no desempenho. Veja quais pastas ocupam mais.",
            "Ver o que ocupa", go=["space", "dirs"])

    boots = f.get("startup") or []
    if boots:
        add(12, "startup", "startup", f"Tirar {_plural(len(boots), 'programa', 'programas')} da inicialização",
            "Abrem junto com o Windows sem precisar. O PC liga mais rápido e você abre quando quiser.", "Tirar", items=boots)

    hidden = snoozed or {}
    out = [s for s in sorted(out, key=lambda s: s["_rank"]) if hidden.get(s["id"], 0) <= now]
    for s in out:
        del s["_rank"]
    return out


def cards(f, now=0.0):
    """Os 4 cartões. level: ok | care | bad | off (sem leitura)."""
    t = f.get("temp") or {}
    limited = _limited(f.get("limit"))
    temp = {"cpu": t.get("cpu"), "gpu": t.get("gpu"), "limited": limited,
            "level": "bad" if _hot(f.get("heat"), now) else "care" if limited
            else "off" if t.get("cpu") is None and t.get("gpu") is None else "ok"}
    d = f.get("drive") or {}
    bad = any(x.get("level") == "bad" for x in f.get("disks") or [])
    care = any(x.get("level") == "care" for x in f.get("disks") or [])
    disk = {"free": d.get("free"), "total": d.get("total"),
            "level": "off" if not d else "bad" if bad or _low_disk(d) else "care" if care else "ok",
            "note": "disco com problema" if bad else "muito cheio" if d and _low_disk(d) else "disco pede atenção" if care
            else "disco saudável" if f.get("disks") else ""}
    week = (f.get("stutter") or {}).get("week", 0)
    b = f.get("boot") or {}
    s = b.get("s")
    boot = {"s": s, "level": "off" if s is None else "care" if s > SLOW_BOOT_S else "ok", "msg": b.get("msg", "")}
    return {"temp": temp, "disk": disk, "stutter": {"week": week, "level": "care" if week else "ok"}, "boot": boot}
