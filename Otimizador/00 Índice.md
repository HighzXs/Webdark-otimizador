---
tags: [mapa, indice]
atualizado: 2026-12-21
versao: 1.4.9
---
# Mapa do WebDark Otimizador

Mapa do código para agentes (e pessoas): diz **onde fica cada coisa** para alterar só o necessário sem ler o projeto inteiro.

## Como usar
1. Ache a tela ou o recurso abaixo.
2. A nota diz o arquivo JS, os métodos da `Api` (webapi.py), os eventos e o módulo Python que fazem o trabalho.
3. Abra só esses arquivos. Procure pelo **nome da função** (números de linha mudam).
4. Mudou a estrutura (arquivo, tela, método da Api, evento novo)? **Atualize a nota correspondente aqui.**

## Visão geral
- [[Arquitetura]]: como Python e HTML conversam
- [[Eventos]]: todos os eventos Python → JS e a tela dona de cada um
- [[Receitas]]: passo a passo para mudanças comuns
- [[Build e release]]: gerar o .exe, versão, atualizador
- [[Recomendações]]: dicas pelo seu uso (aviso no canto, opt-in em Configurações; o Início usa na fila)
- [[Plano Início e algoritmo]]: redesenho combinado em 2026-12-21 (fase 1 feita na branch claude/beta; algoritmo ainda não)
- Modo game por dentro: [[gamemode.py]] (apps), [[gamequiet.py]] (serviços e apps fechados no jogo), [[gamepower.py]] (energia de jogo), [[selflean.py]] (o WebDark em repouso)
- [[Legado]]: arquivos antigos (Tk) que **não** fazem parte do app

## Telas (menu lateral, em seções desde 2026-12-04)
Desde 2026-12-29 o menu é enxuto e sem modo simples/completo: Início, Jogos (Modo game, FPS, Input Lag), Sistema (Ajustes, Memória, Privacidade), Rede, Limpeza (Limpeza, Armazenamento), Apps, Saúde (Saúde, BIOS), Dock, Ajuda, Configurações. As telas de um grupo aparecem numa fileira no alto. Ver [[core.js]].

| Seção | Menu (id) | Nota | Abas |
|---|---|---|---|
| | Início (`home`) | [[Início]] | (sem abas) |
| Otimização | FPS (`fps`) | [[Otimização]] | Ajustes, Verificação |
| | Input Lag (`input`) | [[Otimização]] | (sem abas) |
| | Sistema (`system`) | [[Otimização]] | Ajustes, Energia e clock |
| | Memória (`mem`) | [[Otimização]] | Uso e programas, Ajustes |
| | Rede (`net`) | [[Otimização]] | Conexão, Ajustes |
| | Armazenamento (`storage`) | [[Otimização]] | (sem abas) |
| | BIOS (`bios`) | [[Hardware e BIOS]] | Leituras, Passo a passo |
| Sistema | Limpeza (`space`) | [[Limpeza]] | Limpeza, Pastas, Arquivos grandes, Duplicados, Downloads antigos, Drivers |
| | Apps (`apps`) | [[Apps]] | Programas instalados, Sem uso, Bloatware, Inicialização |
| | Privacidade (`privacy`) | [[Otimização]] | (sem abas) |
| | Saúde (`protect`) | [[Saúde]] | Saúde, Temperatura, Processos, Travadas, Ao vivo e ficha |
| | Dock (`dock`) | [[Dock]] | (sem abas) |
| | Ajuda (`help`) | [[Ajuda]] | (sem abas) |
| | Configurações (`settings`) | [[Configurações]] | (sem abas) |

Decisões da UI nova e das fases: ver `PRODUCT.md` na raiz.

## Backend (Python)
[[webapi.py]] · [[webapp.py]] · [[backend.py]] · [[thermal.py]] · [[netopt.py]] · [[mem.py]] · [[memwatch.py]] · [[svcopt.py]] · [[system.py]] · [[health.py]] · [[startup.py]] · [[boottime.py]] · [[bgcalm.py]] · [[cpu.py]] · [[tweaks.py]] · [[regtweaks.py]] · [[risk.py]] · [[updater.py]] · [[installer.py]] · [[pacote.py]] · [[gamecheck.py]] · [[hwcheck.py]] · [[limitacoes.py]] · `drivers.py` (Limpeza → Drivers: pacotes e instaladores antigos, apaga o marcado; tela `web/pagesdrivers.js`, Api `drv_scan`/`drv_delete`, eventos `drv:*`) · [[winframe.py]] · [[gamemode.py]] · [[gamequiet.py]] · [[autopt.py]] · [[modelo.py]] · [[travadas.py]] · `fila.py` (fila do Início, ver [[Início]]) · `coleta.py` + `diagnostico.py` (o que o PC fazia durante o benchmark e o que o está segurando) · `famous.py` (Cinebench R23 + FurMark 2 via winget, estresse; tela `web/pagesfamous.js`, Api `famous_*`) · `score.py` (nota do PC: CPU, memória, disco, 3D em `web/pagesscore.js`) · `undo.py` (voltar tudo, Configurações) · `bench.py` (benchmark ajuste por ajuste, ver [[bench.py]]) · `relatorio.py` (texto de uma travada para uma IA, ver [[travadas.py]]) · `limite.py` (CPU segurada pelo PC, ver [[Início]]; também na ficha e na tela BIOS, ver [[Hardware e BIOS]]) · [[betaswap.py]] · [[dock.py]] · [[bugreport.py]] · [[usage.py]] · [[recs.py]] · [[lastuse.py]] · `novidades.py` (janela "o que mudou", uma vez por versão; trocar `VERSAO` e as listas a cada release) · [[Utilitários]] (settings, cache, memtrim, single, tray, overlay, version)

## Frontend (web/)
[[core.js]] · [[search.js]] (pesquisa) · [[CSS]] · [[index.html]] · telas de ajustes em `web/pagestweaks.js` ([[Otimização]])
