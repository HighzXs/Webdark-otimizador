---
tags: [plano]
atualizado: 2026-12-21
---
# Plano: Início novo, modo simples e algoritmo

Combinado com o dono em 2026-12-21. Fase 1 feita na branch claude/beta (2026-12-21); o dono ainda vai testar. Fase 2 não começou.

**Por quê:** há tantas opções que ele não sabe para onde ir para otimizar o PC. O app precisa dizer o que fazer primeiro.

## Fase 1: redesenho
- **Início** = fila do que fazer + 4 cartões pequenos (temperatura, disco, travadas, tempo para ligar). Saem do Início o radar, a nota 0-100, os gráficos ao vivo e a ficha técnica.
- **Fila** com quatro fontes: fechar programas ([[recs.py]]), limpar o disco, ajustes seguros e inicialização, problemas vistos (travadas, temperatura, disco com defeito, reinício pendente, demora para ligar).
- **Botão de cada passo** abre uma janela curta (o que vai fazer e o ganho esperado) e só executa depois do clique de confirmar, sem sair do Início.
- **Modo simples** (padrão para todos): menu com Início, Memória, Armazenamento, Limpeza, Apps, Saúde e Configurações (mudado em 2026-12-21: só Início e Travadas era pouco). Uma chave no pé do menu mostra o completo; a escolha é lembrada.
- Depois que ele testar: as telas do modo avançado são refeitas **uma por vez**, no estilo da aba Travadas (resumo em cima, detalhe ao clicar).

### Escolhas do Claude (o dono pode mudar)
- Ordem da fila: problemas primeiro, depois maior ganho estimado. No máximo 5 passos. Sem passos: "Tudo certo".
- Link para tela escondida (fila, pesquisa, dicas) abre a tela mesmo assim; o menu continua simples.
- Aviso único para quem já usa: onde fica a chave do menu completo.
- Gráficos ao vivo e ficha técnica vão para Saúde. "Otimizar tudo" vira o passo de ajustes seguros.
- O Início não pode ficar mais lento para abrir: leituras demoradas vêm do cache ou rodam depois (`later`).
- Modo simples só esconde telas; Dock, aviso de jogo, vigia de temperatura e Travadas continuam rodando.

## Fase 2: algoritmo
- Leve e local. Junta processos, temperatura, travadas, discos, memória (inclusive arquivo de paginação e memória compactada), frequência da RAM, ajustes já aplicados, tempo de inicialização e logs do Windows, e ordena o que mais vale fazer. Alimenta a fila.
- **Disco:** foto periódica do tamanho das pastas com o PC parado, comparando com a anterior. O programa culpado é deduzido pelo caminho, e o texto deve dizer que é dedução.
- **Aviso de padrão:** já na primeira vez que uma pasta cresce muito (alguns GB). Escrever como suspeita, porque instalação de jogo também cresce assim.
- Não prometer ganho que não foi medido.
- A decidir depois da fase 1: limite exato de crescimento e de quanto em quanto tempo tirar a foto.
