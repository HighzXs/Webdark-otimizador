"""Treina o modelo do "otimizar ao abrir o jogo" com cenários inventados e grava os pesos em modelo_pesos.py.

    python treino/treinar.py

Regressão logística em Python puro (nada de numpy no pacote). O modelo aprende a regra que gerou os cenários,
com ruído; o que é seu (o que você reabre) entra depois, no autopt.py.
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import modelo  # noqa: E402


def scenario(rng):
    s = {"ram_used": rng.uniform(0.35, 0.99), "cpu_total": rng.uniform(0.02, 1.0),
         "ram_mb": math.exp(rng.uniform(math.log(20), math.log(3000))), "cpu": rng.choice([0, 0, rng.uniform(0, 30)]),
         "gpu": rng.choice([0, 0, 0, rng.uniform(0, 40)]), "idle_min": rng.choice([0, rng.uniform(0, 10000)]),
         "week_min": rng.choice([0, 0, rng.uniform(0, 1500)])}
    # o "professor": vale fechar quando falta RAM (ou CPU) e o programa pesa, está parado e você quase não usa
    pressure = max(0.0, s["ram_used"] - 0.72) * 9 + max(0.0, s["cpu_total"] - 0.7) * 3
    weight = min(s["ram_mb"] / 250, 4) + s["cpu"] / 6 + s["gpu"] / 6
    unused = min(s["idle_min"] / 60, 3) - min(s["week_min"] / 120, 4)
    score = pressure * 1.6 + weight * 1.3 + unused * 0.6 - 4.2 + rng.gauss(0, 0.5)
    return s, 1 if score > 0 and s["ram_used"] > 0.6 and s["ram_mb"] >= 60 else 0


def train(n=20000, epochs=60, seed=7):
    rng = random.Random(seed)
    data = [(modelo.features(s), y) for s, y in (scenario(rng) for _ in range(n))]
    w = [0.0] * (len(data[0][0]) + 1)
    rate = 0.3
    for _ in range(epochs):
        rng.shuffle(data)
        for x, y in data:
            z = w[0] + sum(a * b for a, b in zip(w[1:], x))
            err = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z)))) - y
            w[0] -= rate * err
            for i, v in enumerate(x, 1):
                w[i] -= rate * err * v
        rate *= 0.92
    return w


def accuracy(w, n=4000, seed=99):
    rng, hit = random.Random(seed), 0
    for _ in range(n):
        s, y = scenario(rng)
        hit += (modelo.score(s, w) >= 0.5) == bool(y)
    return hit / n


if __name__ == "__main__":
    w = train()
    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modelo_pesos.py")
    with open(out, "w", encoding="utf-8") as f:
        f.write('"""Gerado por treino/treinar.py. Não editar à mão."""\n')
        f.write("PESOS = [%s]\n" % ", ".join(f"{v:.4f}" for v in w))
    print(f"acerto em cenários novos: {accuracy(w):.1%}")
