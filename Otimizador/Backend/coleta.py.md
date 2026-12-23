---
tags: [backend]
---
# coleta.py + diagnostico.py — otimização personalizada

Rodam dentro do `famous.py` (Saúde > Benchmark). `coleta.Sampler`: 1 leitura/s por fase (repouso, cpu, gpu), nvidia-smi a cada 2 s, quem usava CPU/RAM. Guarda as 10 últimas em `coletas/` (futuro material de treino).

`diagnostico.analyze` -> achados com prova e conselho; `missing` (o que o PC não deixou medir) e `noisy` (quem disputou o processador: a corrida não serve para comparar). Ajuste suspeito: um por vez (`famous.try_off`, Api `famous_try`/`famous_revert`, `famous_trial.json`); o próximo "Pontuar" decide em `famous.settle` e religa sozinho se não ajudou.

`remoto/` (não faz parte do app): `gerar.ps1` cria a pasta que o amigo roda para ligar/desligar SSH só pelo ZeroTier, com a chave do dono, por 8 h.

Configurações > Assistente de IA (só na beta): `suporte.py` + Api `support_*`. Quem ajuda gera um código; quem recebe cola e confirma com SIM na janela do `acesso.ps1`. O código só aceita IPv4 privado e chave com a marca `webdark-suporte` (nada de texto solto virar comando). O "ligar" anota a rede em `estado.json`; o "desligar" sai dela e apaga a chave pela marca. Testes em `tests/test_suporte.py`.
