---
tags: [backend]
---
# coleta.py + diagnostico.py — otimização personalizada

Rodam dentro do `famous.py` (Saúde > Benchmark). `coleta.Sampler`: 1 leitura/s por fase (repouso, cpu, gpu), nvidia-smi a cada 2 s, quem usava CPU/RAM. Guarda as 10 últimas em `coletas/` (futuro material de treino).

`diagnostico.analyze` -> achados com prova e conselho (energia/calor da GPU, CPU limitada, programas em repouso, RAM, disco). Sem prova, não fala. Em calor/limite sugere desligar os `HEAT_TWEAKS` ligados; a tela desliga com confirmação e a pessoa mede de novo.

`remoto/` (não faz parte do app): `gerar.ps1` cria a pasta que o amigo roda para ligar/desligar SSH só pelo ZeroTier, com a chave do dono, por 8 h.
