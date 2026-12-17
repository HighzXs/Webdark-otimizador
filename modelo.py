"""Modelo leve que dá uma nota de 0 a 1 para "vale fechar este programa agora?". Só ordena e decide entre os
programas que VOCÊ liberou; as regras duras (som, janela, protegido, jogo) ficam fora dele, em usage.py e autopt.py.

Sinais: {"ram_used": 0..1, "cpu_total": 0..1, "ram_mb", "cpu": %, "gpu": %, "idle_min": desde o último uso,
"week_min": minutos em foco por semana}. Pesos em modelo_pesos.py (treino/treinar.py).
"""
import math


def features(s):
    return [max(0.0, s["ram_used"] - 0.72) * 5, max(0.0, s["cpu_total"] - 0.7) * 3, min(s["ram_mb"] / 250, 4) / 2,
            min(s["cpu"], 30) / 10, min(s["gpu"], 30) / 10, min(s["idle_min"] / 60, 3) / 2, min(s["week_min"] / 120, 4) / 2,
            1.0 if s["ram_used"] > 0.6 else 0.0, 1.0 if s["ram_mb"] >= 60 else 0.0]


def score(signals, weights=None):
    if weights is None:
        from modelo_pesos import PESOS as weights
    z = weights[0] + sum(w * x for w, x in zip(weights[1:], features(signals)))
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))
