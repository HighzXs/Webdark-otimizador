"""O processador está sendo segurado pelo PC (calor ou energia)? Só leitura, sem administrador.

Duas fontes:
- agora: o contador "% Performance Limit" do Windows (100 = livre). Clock baixo sozinho não quer dizer nada: em
  repouso o processador abaixa para economizar.
- histórico: evento 37 de Kernel-Processor-Power no log System ("velocidade limitada pelo firmware"), um por núcleo,
  com há quantos segundos estava assim. Avisos curtos logo depois de ligar são normais, por isso só contam os longos.
"""
import subprocess
import time

import boottime

LOG_QUERY = ("*[System[Provider[@Name='Microsoft-Windows-Kernel-Processor-Power'] and EventID=37 "
             "and TimeCreated[timediff(@SystemTime) <= 604800000]]]")
MIN_S = 60                       # aviso mais curto que isso não conta
NOW_PCT = 95                     # abaixo disso está limitado agora
COUNTER = r"\Processor Information(_Total)\% Performance Limit"


def summarize(events):
    """events: boottime.parse() -> {"count": vezes que ficou limitado por MIN_S ou mais, "last": "dd/mm" da última}."""
    times = {}                                           # um aviso por núcleo no mesmo minuto conta uma vez
    for e in events:
        if e["id"] != 37 or not e["t"]:
            continue
        try:
            seconds = int(e["data"].get("CapDurationInSeconds") or 0)
        except ValueError:
            continue
        if seconds >= MIN_S:
            times[e["t"].replace(second=0)] = e["t"]
    last = boottime._local(max(times.values()))[:5] if times else ""
    return {"count": len(times), "last": last}


def history():
    """Os últimos 7 dias do log. Sem como ler: nada."""
    try:
        r = subprocess.run(["wevtutil", "qe", "System", f"/q:{LOG_QUERY}", "/c:400", "/rd:true", "/f:xml"],
                           capture_output=True, timeout=20, creationflags=boottime.CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return {"count": 0, "last": ""}
    return summarize(boottime.parse(boottime._decode(r.stdout)))


def describe(r):
    """read() -> {"status": "ok" | "adjust" | "unknown", "value", "desc"} para a tela BIOS e a ficha."""
    now, count = r.get("now"), r.get("count") or 0
    past = f"Nos últimos 7 dias isso aconteceu {count} {'vez' if count == 1 else 'vezes'} (última em {r.get('last')})." if count else ""
    cause = "O Windows não diz se é calor ou energia: veja a temperatura, a limpeza do cooler e, no notebook, a fonte."
    if now is not None and now < NOW_PCT:
        return {"status": "adjust", "value": f"Limitado agora: {now:.0f}%", "desc": " ".join(x for x in (past, cause) if x)}
    if count:
        return {"status": "adjust", "value": "Livre agora, mas já foi limitado", "desc": f"{past} {cause}"}
    if now is None:
        return {"status": "unknown", "value": "Sem leitura", "desc": "Este PC não informa o limite do processador."}
    return {"status": "ok", "value": "Sem limite", "desc": "O Windows não está segurando o processador, nem registrou isso nos últimos 7 dias."}


def read():
    """-> {"count", "last", "now"}."""
    return dict(history(), now=current())


def current():
    """% do limite de desempenho agora (100 = livre), ou None."""
    try:
        import win32pdh
        q = win32pdh.OpenQuery()
        try:
            c = win32pdh.AddEnglishCounter(q, COUNTER)
            win32pdh.CollectQueryData(q)
            value = float(win32pdh.GetFormattedCounterValue(c, win32pdh.PDH_FMT_DOUBLE)[1])
        finally:
            win32pdh.CloseQuery(q)
        return value if 0 < value <= 100 else None
    except Exception:
        return None


if __name__ == "__main__":
    t = time.time()
    print(read(), f"| {time.time() - t:.2f} s")
