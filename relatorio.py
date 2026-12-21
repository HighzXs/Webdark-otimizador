"""Texto de uma travada para a pessoa colar numa IA que ela conhece, quando o WebDark não sabe a causa.

Nada é enviado: o texto só vai para a área de transferência, e a pessoa vê antes. Nome do PC, pasta do usuário,
endereços IP e e-mails saem do texto.
"""
import html
import json
import platform
import re
import subprocess
import time

NO_WINDOW = 0x08000000
AROUND = 120                     # s de log do Windows antes e depois do momento
MAX_EVENTS = 30


def clean(text, pc=None):
    pc = platform.node() if pc is None else pc
    if pc:
        text = re.sub(re.escape(pc), "PC", text, flags=re.I)
    text = re.sub(r"(?i)([a-z]:\\users\\)[^\\\r\n\"']+", r"\1usuario", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "(e-mail)", text)
    return re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "(ip)", text)


def parse_events(xml):
    """XML do wevtutil (/f:RenderedXml) -> linhas "hora | origem id | mensagem"."""
    out = []
    for e in xml.split("</Event>"):
        p = re.search(r"Provider Name=['\"]([^'\"]+)", e)
        i = re.search(r"<EventID[^>]*>(\d+)<", e)
        t = re.search(r"SystemTime=['\"]([^'\"]{19})", e)
        if not (p and i and t):
            continue
        m = re.search(r"<Message>(.*?)</Message>", e, re.S)
        msg = " ".join(html.unescape(m[1]).split())[:200] if m else ""
        out.append(f"{t[1]} UTC | {p[1]} {i[1]} | {msg}")
    return out


def windows_log(t, log="System"):
    """Avisos e erros do Windows em volta do momento `t`."""
    a, b = (time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(x)) for x in (t - AROUND, t + AROUND))
    query = f"*[System[(Level=1 or Level=2 or Level=3) and TimeCreated[@SystemTime>='{a}' and @SystemTime<='{b}']]]"
    try:
        r = subprocess.run(["wevtutil", "qe", log, f"/q:{query}", f"/c:{MAX_EVENTS}", "/f:RenderedXml"],
                           capture_output=True, timeout=20, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return []
    try:
        text = r.stdout.decode("utf-8")
    except UnicodeDecodeError:
        text = r.stdout.decode("mbcs", "replace")
    return parse_events(text)


def pc_line():
    import psutil
    import winreg
    cpu = ""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            cpu = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
    except OSError:
        pass
    import health
    return (f"{'Notebook' if health.is_laptop() else 'PC de mesa'}, {cpu}, {psutil.virtual_memory().total / 1024 ** 3:.0f} GB de RAM, "
            f"Windows {platform.release()} ({platform.version()})")


def build(event):
    """event: um registro de travadas.json -> o texto pronto para colar."""
    kind = {"engasgo": "engasgou", "congelou": "congelou", "desligou": "desligou sozinho"}.get(event.get("kind"), "travou")
    lines = [
        "Meu PC com Windows travou e o otimizador não soube dizer a causa com certeza. Com os dados abaixo, explique em "
        "palavras simples o que provavelmente aconteceu, o que confirmaria e o que fazer. Se os dados não bastarem, diga isso "
        "e não invente. Não sugira apagar cache de navegador nem desligar proteções.",
        "",
        f"PC: {pc_line()}",
        f"Quando: {time.strftime('%d/%m/%Y %H:%M:%S', time.localtime(event['t']))}",
        f"O que houve: {kind}" + (f" por {event.get('ms', 0) / 1000:.1f} s" if event.get("ms") else "")
        + f" | {event.get('game') or ''}",
        f"Palpite do otimizador: {event.get('cause')} ({event.get('detail')})",
        "",
        "Pior leitura em volta do momento (avail/total/free/standby em MB, disk_ms = resposta do disco, "
        "pages_in = páginas lidas do disco por segundo, perf = % do clock):",
        json.dumps(event.get("sample") or {}, ensure_ascii=False),
        "Programas que mais usavam (cpu em %, io em MB/s, ram em MB):",
        json.dumps(event.get("busy") or {}, ensure_ascii=False),
        "",
        f"Avisos e erros do Windows {AROUND // 60} minutos antes e depois:",
    ]
    found = windows_log(event["t"]) + windows_log(event["t"], "Application")
    lines += found or ["(nenhum)"]
    return clean("\n".join(lines))
