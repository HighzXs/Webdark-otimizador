"""Aba Limitações (tela BIOS): o que está segurando o PC, parado e com carga. Só leitura.

Parado, o processador quase sempre aparece sem limite: os limites de energia e calor só aparecem com carga. Por isso há um
teste curto que ocupa todos os núcleos e acompanha clock, temperatura e o limite do Windows.
"""
import shutil
import subprocess
import threading

import psutil

import bench
import cpu
import limite

WARMUP, SECONDS = 3, 12
HOT_PEAK = 95


def _row(title, value, status, desc=""):
    return {"title": title, "value": value, "status": status, "desc": desc}


def plan_rows(max_pct, boost, mhz, on_battery):
    """Cada argumento é o valor do plano de energia em uso, ou None se o PC não tem a opção."""
    rows = []
    if on_battery is not None:
        rows.append(_row("Energia", "Na bateria", "adjust", "Na bateria o notebook segura o processador e a placa de vídeo. "
                         "Ligue o carregador para jogar.") if on_battery else _row("Energia", "Na tomada", "ok"))
    if max_pct is not None:
        rows.append(_row("Processador máximo no plano de energia", f"{max_pct}%", "ok" if max_pct >= 100 else "adjust",
                         "" if max_pct >= 100 else "O plano de energia impede o processador de passar disso. "
                         "Ajuste em Sistema, Energia e clock."))
    if boost is not None:
        rows.append(_row("Turbo no plano de energia", "Desligado" if boost == 0 else "Ligado",
                         "adjust" if boost == 0 else "ok",
                         "Sem turbo o processador não passa do clock base." if boost == 0 else ""))
    if mhz:
        rows.append(_row("Limite de frequência no plano de energia", f"{mhz} MHz", "adjust",
                         "Alguém definiu um teto de clock. Ajuste em Sistema, Energia e clock."))
    return rows


def parse_gpu(line):
    """"16, 16, 50.00, 30.00" (largura atual, largura máxima, potência padrão, potência em vigor) -> linhas."""
    parts = [x.strip() for x in line.split(",")]
    if len(parts) != 4:
        return []
    num = []
    for raw in parts:
        try:
            num.append(float(raw))
        except ValueError:
            num.append(None)                              # "[N/A]": o PC não informa
    cur, top, default, now = num
    rows = []
    if cur and top:
        rows.append(_row("Ligação PCIe da placa de vídeo", f"x{cur:.0f} de x{top:.0f}", "ok" if cur >= top else "adjust",
                         "" if cur >= top else "A placa está usando menos linhas do que aceita. No desktop, confira se ela "
                         "está no slot de cima. Em notebook isso é do projeto e não dá para mudar."))
    if default and now:
        rows.append(_row("Potência da placa de vídeo", f"{now:.0f} W de {default:.0f} W", "info",
                         "Em notebook é normal a potência em vigor ficar abaixo do padrão: ela sobe e desce conforme o calor "
                         "e o uso." if now < default else ""))
    return rows


def gpu_rows():
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    try:
        r = subprocess.run([exe, "--query-gpu=pcie.link.width.current,pcie.link.width.max,power.default_limit,enforced.power.limit",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=8,
                           creationflags=0x08000000)
    except (OSError, subprocess.SubprocessError):
        return []
    return parse_gpu(r.stdout.strip().split("\n")[0]) if r.returncode == 0 else []


def read():
    """Os limites que dá para ver sem forçar o PC."""
    battery = psutil.sensors_battery()
    on_battery = None if battery is None else not battery.power_plugged
    column = 1 if on_battery else 0
    values = []
    for key in ("max", "boost", "freq"):
        try:
            v = cpu.read(key)
        except OSError:
            v = None
        values.append(v[column] if v else None)
    lim = limite.describe(limite.read())
    return ([_row("Windows segurando o processador", lim["value"], lim["status"], lim["desc"])]
            + plan_rows(*values, on_battery) + gpu_rows())


def verdict(m, clock, base):
    """m: bench.measure(); clock e base em MHz (ou None). -> linha com o resultado do teste com carga."""
    ghz = lambda v: f"{v / 1000:.2f}".replace(".", ",") + " GHz"
    facts = []
    if clock:
        facts.append(f"clock médio {ghz(clock)}" + (f" (base {ghz(base)})" if base else ""))
    if m.get("peak") is not None:
        facts.append(f"pico de {m['peak']:.0f} °C")
    if m.get("limit") is not None:
        facts.append(f"limite do Windows {m['limit']:.0f}%")
    facts = ("Durante o teste: " + ", ".join(facts) + ". ") if facts else ""
    if m.get("hot") or (m.get("peak") or 0) >= HOT_PEAK:
        return _row("Teste com carga", "Limitado por calor", "adjust",
                    facts + "Limpe o cooler e as entradas de ar e, no notebook, use numa mesa dura.")
    if m.get("limit") is not None and m["limit"] < limite.NOW_PCT:
        return _row("Teste com carga", "O Windows segurou o processador", "adjust",
                    facts + "Pode ser calor ou energia: veja a temperatura, o plano de energia e o carregador.")
    if clock and base and clock < base * 0.95:
        return _row("Teste com carga", "Abaixo do clock base", "adjust",
                    facts + "Normalmente é o limite de energia do notebook ou da placa-mãe.")
    if clock is None and m.get("limit") is None:
        return _row("Teste com carga", "Sem leitura", "unknown", facts + "Este PC não informa o clock nem o limite.")
    return _row("Teste com carga", "Não está limitando", "ok", facts + "O processador aguentou a carga sem ser segurado.")


class Runner:
    def __init__(self, temp_fn):
        self._temp_fn = temp_fn
        self._cancel = threading.Event()
        self.running = False

    def cancel(self):
        self._cancel.set()

    def start(self, done):
        """Roda o teste em segundo plano e chama done(linha), com None se foi cancelado."""
        if self.running:
            return
        self.running = True
        self._cancel.clear()

        def work():
            row, clocks = None, []

            def sample():                                  # bench.measure chama uma vez por segundo
                try:
                    live = cpu.live()
                    if live:
                        clocks.append(live[0])
                except OSError:
                    pass
                return self._temp_fn()

            try:
                m = bench.measure(sample, self._cancel, warmup=WARMUP, seconds=SECONDS)
                if m is not None:
                    used = clocks[WARMUP:]
                    freq = psutil.cpu_freq()
                    row = verdict(m, sum(used) / len(used) if used else None, freq.max if freq else None)
            except Exception as e:
                row = _row("Teste com carga", "O teste falhou", "unknown", str(e)[:200])
            finally:
                self.running = False
                done(row)

        threading.Thread(target=work, daemon=True, name="limitacoes").start()
