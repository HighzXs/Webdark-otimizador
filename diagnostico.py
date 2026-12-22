"""Do que foi medido no benchmark -> o que está segurando ESTE PC, com os números que provam. Sem prova, não fala.

Cada achado: {"id", "title", "proof", "advice", "off": [ajustes que vale desligar e medir de novo]}.
"""
from statistics import median

# ajustes que gastam energia e esquentam: os primeiros suspeitos quando o problema é calor ou limite
HEAT_TWEAKS = ("timer", "usb_suspend", "pcie_aspm", "throttle", "cpu_perf")
NOISY = 8                                  # % do processador que já atrapalha a comparação
IGNORE = ("cinebench.exe", "furmark.exe", "webdark.exe", "webdark-beta.exe", "nvidia-smi.exe")


def _values(samples, phase, key):
    return [s[key] for s in samples if s["phase"] == phase and s.get(key) is not None]


def _share(samples, phase, test):
    rows = [s for s in samples if s["phase"] == phase and "gpu_use" in s]
    return sum(1 for s in rows if test(s)) / len(rows) if rows else 0.0


def _mid(samples, phase, key, digits=0):
    v = _values(samples, phase, key)
    if not v:
        return None
    return round(median(v), digits) if digits else round(median(v))


def missing(samples):
    """O que este PC não deixou medir: sem isso, "nada de errado" não vale."""
    out = []
    if not _values(samples, "gpu", "gpu_use"):
        out.append("placa de vídeo")
    if not _values(samples, "cpu", "cpu_temp"):
        out.append("temperatura do processador")
    if not _values(samples, "cpu", "limit"):
        out.append("limite do processador")
    return out


def noisy(busy):
    """Programas que disputaram o processador: com eles a nota não serve para comparar."""
    out = {}
    for phase in ("repouso", "cpu"):
        for name, v in (busy.get(phase) or {}).get("cpu") or []:
            if v >= NOISY and name.lower() not in IGNORE:
                out[name] = max(v, out.get(name, 0))
    return [n for n, _ in sorted(out.items(), key=lambda kv: -kv[1])]


def analyze(samples, busy, heat_on=()):
    """heat_on: [(chave, nome)] dos HEAT_TWEAKS ligados neste PC."""
    out = []

    def add(fid, title, proof, advice, heat=False):
        off = [{"key": k, "name": n} for k, n in heat_on] if heat else []
        if off:
            advice += " Há ajustes que gastam energia ligados: teste um por vez."
        out.append({"id": fid, "title": title, "proof": proof, "advice": advice, "off": off})

    working = lambda s: s.get("gpu_use", 0) >= 90
    slowed = lambda s: s.get("gpu_mhz_max") and s.get("gpu_mhz", 0) < s["gpu_mhz_max"] * 0.7
    if _share(samples, "gpu", lambda s: working(s) and s.get("gpu_cap") and slowed(s)) >= 0.5:
        add("gpu_power", "Placa de vídeo segurada pela energia",
            f"{_mid(samples, 'gpu', 'gpu_w')} W de {_mid(samples, 'gpu', 'gpu_w_max')} W, "
            f"{_mid(samples, 'gpu', 'gpu_mhz')} MHz de {_mid(samples, 'gpu', 'gpu_mhz_max')}, "
            f"{_mid(samples, 'gpu', 'gpu_temp')} °C.",
            "O limite é do fabricante ou do modo de desempenho. Confira se está no carregador e no modo de desempenho "
            "do programa do PC. O WebDark não muda esse limite. O FurMark força mais que jogo: no jogo pode não acontecer.")
    hot_gpu = max(_values(samples, "gpu", "gpu_temp"), default=0)
    if hot_gpu >= 84 or _share(samples, "gpu", lambda s: s.get("gpu_hard_heat")) >= 0.2:
        add("gpu_heat", "Placa de vídeo esquentando demais", f"Chegou a {round(hot_gpu)} °C no teste.",
            "Limpe as saídas de ar, levante o notebook e veja a pasta térmica se isso é novo.", heat=True)

    limit, temp = _mid(samples, "cpu", "limit"), max(_values(samples, "cpu", "cpu_temp"), default=0)
    if limit is not None and limit < 90:
        add("cpu_limit", "Processador segurado pelo PC", f"O Windows mostrou {limit}% do limite de desempenho durante o teste"
            + (f", a {round(temp)} °C." if temp else "."),
            "É calor ou energia. Confira o carregador, o modo de desempenho e a ventilação.", heat=True)
    elif temp >= 95:
        add("cpu_heat", "Processador esquentando demais", f"Chegou a {round(temp)} °C no teste.",
            "Limpe as saídas de ar e levante o notebook. Se é novo, a pasta térmica pode estar velha.", heat=True)

    idle = busy.get("repouso") or {}
    heavy = [(n, v) for n, v in idle.get("cpu") or [] if v >= 5 and n.lower() not in IGNORE]
    if heavy:
        add("background", "Programas usando o processador com o PC parado",
            ", ".join(f"{n} {v}%" for n, v in heavy) + ".",
            "Feche o que não precisa antes de jogar (tela Processos ou Modo game).")

    avail, total = _mid(samples, "repouso", "avail_mb"), _mid(samples, "repouso", "total_mb")
    if avail is not None and total and avail < total * 0.2:
        ram = [f"{n} ({mb} MB)" for n, mb in idle.get("ram") or [] if n.lower() not in IGNORE]
        add("ram", "Pouca memória livre já com o PC parado",
            f"{round(avail)} MB livres de {round(total)} MB. Quem mais ocupa: {', '.join(ram)}.",
            "Feche esses programas antes de jogar. Se é sempre assim, mais memória resolve.")

    slow = [s for s in samples if (s.get("disk_ms") or 0) >= 50]
    if samples and len(slow) / len(samples) >= 0.05:
        add("disk", "Disco demorando a responder",
            f"{len(slow)} leituras acima de 50 ms (pior: {round(max(s['disk_ms'] for s in slow))} ms).",
            "Veja a saúde do disco na aba Saúde. Em HD, um SSD resolve.")
    return out
