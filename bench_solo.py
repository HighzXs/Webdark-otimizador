"""WebDark-Benchmark.exe: só o benchmark (bench.py), numa janela de texto, para testar em outro PC.

Compilar:  python -m PyInstaller --onefile --console --uac-admin --name WebDark-Benchmark --distpath dist/benchmark bench_solo.py
O resultado fica em benchmark-resultado.txt, ao lado do .exe. `--check` só lê os ajustes e faz uma medição curta.
"""
import os
import platform
import sys
import threading
import time

import psutil

import backend as bk
import bench
import thermal

WORD = {"melhorou": "Melhorou", "piorou": "Piorou", "troca": "Ganha num lado e perde no outro", "igual": "Sem diferença",
        "falhou": "Não deu para testar"}


def report(state):
    out = [f"Benchmark WebDark | {platform.processor()} | {psutil.virtual_memory().total / 1024 ** 3:.0f} GB | Windows {platform.version()}",
           f"Situação: {state['phase']} | {state['done']} de {state['total']} ajustes" + (f" | {state['error']}" if state["error"] else ""), ""]
    for r in sorted(state["results"], key=lambda r: list(WORD).index(r["verdict"])):
        line = f"{WORD[r['verdict']]}: {r['name']} (estava {'ligado' if r['on0'] else 'desligado'})"
        if r.get("off"):
            line += f" | velocidade {r['speed']:+}%" + ("" if r["temp"] is None else f" | temperatura {r['temp']:+} °C")
            line += f" | desligado: {r['off']} | ligado: {r['on']}"
        out.append(line)
    if state["failed"]:
        out += ["", "NÃO VOLTARAM SOZINHOS: " + ", ".join(state["failed"])]
    if state["final_reboot"]:
        out += ["", "Reinicie o PC para o último ajuste voltar de vez."]
    return "\n".join(out)


def save_report(state):
    path = os.path.join(os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)),
                        "benchmark-resultado.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(report(state))
    return path


def follow(runner):
    """Mostra o andamento até acabar. Ctrl+C cancela e volta tudo."""
    shown = ""
    try:
        while runner.running:
            s = runner.state()
            line = f"[{s['done']}/{s['total']}] {s['now']}"
            if line != shown:
                print(line, flush=True)
                shown = line
            save_report(s)
            time.sleep(2)
    except KeyboardInterrupt:
        print("\nCancelando e voltando os ajustes. Não feche a janela.", flush=True)
        runner.cancel()
    s = runner.state()
    print("\n" + report(s))
    print("\nSalvo em:", save_report(s))


def main(argv):
    temp = thermal.QuickTemp(thermal.Sensor()).read
    if "--check" in argv:
        c = bench.candidates()
        print(f"ajustes: {len(c)} | pedem reiniciar: {sum(x['reboot'] for x in c)}")
        print(bench.measure(temp, threading.Event(), warmup=2, seconds=5))
        return
    if not bk.is_admin():
        print("Precisa abrir como administrador.")
        return
    runner = bench.Runner(temp)
    if bench.ARG in argv:                                   # reaberto depois de um reinício
        print("Continuando o teste. Ctrl+C cancela e volta tudo.")
        runner.resume()
        return follow(runner)
    if runner.state()["phase"] == "run":
        a = input("Há um teste parado no meio. [C]ontinuar ou [D]esfazer? ").strip().lower()
        if a.startswith("d"):
            runner.cancel()
            print("Desfeito.")
        elif a.startswith("c"):
            runner.resume()
            follow(runner)
        return
    plan = runner.plan()
    print(f"""BENCHMARK WEBDARK
Testa cada ajuste sem risco ligado e desligado e volta ao que era. Usa o processador no máximo: o PC esquenta.
{plan['quick']} ajustes sem reiniciar (uns {plan['quick'] * 4} minutos) e {plan['reboot']} que pedem reiniciar.
Um ponto de restauração é criado antes. Não use o PC durante o teste.
""")
    if input("Começar? [s/N] ").strip().lower() != "s":
        return
    reboots = input("Testar também os que pedem reiniciar? O PC reinicia sozinho várias vezes e programas abertos "
                    "fecham sem salvar. [s/N] ").strip().lower() == "s"
    runner.start(reboots)
    follow(runner)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if stream:
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print("Erro:", e)
    if "--check" not in sys.argv:
        input("\nAperte Enter para fechar.")
