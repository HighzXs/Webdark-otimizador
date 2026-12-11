"""Quanto o Windows levou para ligar, medido pelo próprio Windows (Inicialização > cartão "Tempo para ligar").

Lê o log Microsoft-Windows-Diagnostics-Performance/Operational (o mesmo que o Visualizador de Eventos mostra):
- evento 100: um boot. BootTime = do logo até a área de trabalho pronta (ms); MainPathBootTime = até a área de
  trabalho aparecer; BootPostBootTime = o "depois" (programas que abrem com o Windows).
- eventos 101 a 110: quem atrasou aquele boot (programa, driver, serviço…), com TotalTime e DegradationTime (ms).

Só leitura: nada é alterado. Precisa de administrador (o log é protegido); sem admin ou com o log desligado volta vazio.
Roda uma vez por pedido (wevtutil, uns 100-500 ms), nunca em laço.
"""
import calendar
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import datetime

LOG = "Microsoft-Windows-Diagnostics-Performance/Operational"
QUERY = "*[System[(EventID>=100 and EventID<=110)]]"
KIND = {101: "app", 102: "driver", 103: "service", 104: "core", 105: "focus", 106: "background",
        107: "app", 108: "app", 109: "device", 110: "session"}
CREATE_NO_WINDOW = 0x08000000
NEAR = 600                     # s: eventos 101-110 desse tanto em volta do evento 100 contam para aquele boot


def _time(s):
    """'2026-12-11T15:07:55.1234567Z' -> datetime (sem fuso). None se não der."""
    if not s:
        return None
    s = s.rstrip("Z").split(".")[0]
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None


def _local(dt):
    """Hora do evento (UTC) -> texto na hora do PC."""
    if not dt:
        return ""
    return time.strftime("%d/%m %H:%M", time.localtime(calendar.timegm(dt.timetuple())))


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parse(xml_text):
    """XML do wevtutil (vários <Event> soltos) -> lista de {"id", "t", "data"} do mais novo ao mais velho."""
    if not xml_text or "<Event" not in xml_text:
        return []
    try:
        root = ET.fromstring("<r>" + xml_text.replace('<?xml version="1.0" encoding="UTF-8"?>', "") + "</r>")
    except ET.ParseError:
        return []
    out = []
    for ev in root:
        sysn = next((c for c in ev if c.tag.endswith("System")), None)
        data = next((c for c in ev if c.tag.endswith("EventData")), None)
        if sysn is None:
            continue
        eid = tc = None
        for c in sysn:
            if c.tag.endswith("EventID"):
                eid = _int(c.text)
            elif c.tag.endswith("TimeCreated"):
                tc = _time(c.get("SystemTime"))
        if eid is None:
            continue
        d = {}
        for c in (data if data is not None else []):
            if c.get("Name"):
                d[c.get("Name")] = (c.text or "").strip()
        out.append({"id": eid, "t": tc, "data": d})
    out.sort(key=lambda e: e["t"] or datetime.min, reverse=True)
    return out


def summarize(events, n=5):
    """-> {"boots": [{"when", "total_s", "main_s", "post_s"}…] (mais novo primeiro), "slow": [{"name", "kind", "extra_s"}…]}
    slow = quem atrasou o boot mais recente, do pior ao menor."""
    boots = [e for e in events if e["id"] == 100][:n]
    res = {"boots": [], "slow": []}
    for b in boots:
        d = b["data"]
        tot, main, post = _int(d.get("BootTime")), _int(d.get("MainPathBootTime")), _int(d.get("BootPostBootTime"))
        if tot is None:
            continue
        res["boots"].append({"when": _local(b["t"]),
                             "total_s": round(tot / 1000, 1),
                             "main_s": round(main / 1000, 1) if main is not None else None,
                             "post_s": round(post / 1000, 1) if post is not None else None})
    if boots and boots[0]["t"]:
        t0 = boots[0]["t"]
        seen = {}
        for e in events:
            if not 101 <= e["id"] <= 110 or not e["t"] or abs((e["t"] - t0).total_seconds()) > NEAR:
                continue
            d = e["data"]
            name = d.get("FriendlyName") or d.get("Name") or d.get("AppName") or d.get("FileName") or "?"
            extra = _int(d.get("DegradationTime")) or 0     # só o atraso; TotalTime inclui o tempo normal de abrir
            key = name.lower()
            if extra > seen.get(key, {}).get("ms", -1):
                seen[key] = {"name": name, "kind": KIND.get(e["id"], "app"), "ms": extra}
        res["slow"] = [{"name": v["name"], "kind": v["kind"], "extra_s": round(v["ms"] / 1000, 1)}
                       for v in sorted(seen.values(), key=lambda v: -v["ms"])[:8] if v["ms"] > 0]
    return res


def _decode(raw):
    """O wevtutil escreve em UTF-8 ou UTF-16 conforme o console; nomes com acento podem vir na página do console."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff") or raw[1:2] == b"\x00":
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        for enc in ("oem", "mbcs"):                     # página do console, depois a do Windows (só existem no Windows)
            try:
                return raw.decode(enc, "replace")
            except LookupError:
                pass
        return raw.decode("latin-1", "replace")


def read(n=5):
    """Roda o wevtutil e resume. -> {"ok", "boots", "slow", "msg"}."""
    try:
        r = subprocess.run(["wevtutil", "qe", LOG, f"/q:{QUERY}", "/c:80", "/rd:true", "/f:xml"],
                           capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return {"ok": False, "boots": [], "slow": [], "msg": "Não consegui ler o registro de eventos."}
    text = _decode(r.stdout)
    if r.returncode != 0 and not text.strip():
        return {"ok": False, "boots": [], "slow": [], "msg": "O Windows não deixou ler o tempo de boot (precisa de administrador)."}
    res = summarize(parse(text), n)
    if not res["boots"]:
        return {"ok": False, **res, "msg": "O Windows ainda não guardou nenhum boot medido."}
    return {"ok": True, **res, "msg": ""}
