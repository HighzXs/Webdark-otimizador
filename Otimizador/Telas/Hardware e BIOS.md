---
tags: [tela]
id: bios
js: web/pagesbios.js
---
# Hardware e BIOS (`Pages.bios`)

**JS**: `web/pagesbios.js` → módulo `HW`, tela-mãe `Pages.bios` = `makeGroup` com as abas `hw` (Leituras), `limits` (Limitações) e `biosguide` (Passo a passo). No menu fica em Saúde, na fileira do alto.

**Só lê e explica. Nunca muda nada na BIOS.** A única ação é "Reiniciar e abrir a BIOS" (`bios_reboot`, precisa de admin e modo UEFI), que só reinicia o PC direto na tela da BIOS.

## Leituras (`HW.read`)
- Cartão da placa (ou do notebook): modelo, processador, vídeo, disco do Windows, BIOS (fabricante, versão, data).
- Desenho da placa (`board()`, SVG) feito com os dados lidos: CPU com núcleos e threads, slots de memória ocupados com o tamanho de cada pente, BIOS com o modo, placa de vídeo no PCIe x16, discos NVMe (M.2) e SATA. Leitor de cartão e USB ficam de fora.
- Nota "X de Y em ordem": conta só conferências OK ou Ajustar. Barra em segmentos (em ordem, ajustar, sem leitura) e até 3 cartões de pendência com "Ver passo a passo" (abre a outra aba no item).
- Conferências (`checks()`, montadas no JS): Processador e memória (processador, XMP/EXPO, canal duplo, virtualização), Vídeo e armazenamento (placa de vídeo, driver com mais de 6 meses, Resizable BAR, disco do Windows SSD/HD), Firmware e segurança (UEFI/Legacy, Secure Boot, TPM), Informações (placa, versão da BIOS, memória e slots). Situação: `ok`, `adjust`, `info` (não conta na nota), `unknown` (sem leitura).
- Regras de notebook (`laptop`): XMP e Resizable BAR viram informação (não dá para mudar), e os passos deles somem.
- Placa de vídeo principal = a dedicada (`mainGpu`). Resizable BAR só cobra de RTX 30, RX 6000, Intel Arc ou mais novas.
- "Salvar relatório" manda as conferências para `hw_save_report` (arquivo .txt).

## Limitações (`HW.limits`, [[limitacoes.py]])
O que segura o PC, por grupo: processador e energia, placa de vídeo (PCIe, potência, memória de vídeo), memória (uso, commit, velocidade, canal) e disco (espaço, SSD/HD). O teste de uns 30 s força o processador (`bench.measure`) e depois a placa (`gpu3d.run`, lendo nvidia-smi).

## Passo a passo (`HW.steps`)
Tecla para entrar na BIOS e caminho de cada opção por fabricante (`maker()`: ASUS, MSI, Gigabyte, ASRock, Dell, Lenovo, HP, Acer, Avell; senão texto genérico). Textos em `STEPS`. Primeiro os itens pendentes deste PC, depois os outros para consulta. Sair do modo Legacy tem etiqueta de risco alto.

| O quê | Api ([[webapi.py]]) | Python | Eventos |
|---|---|---|---|
| Ler placa, BIOS e peças | `hw_scan` | [[hwcheck.py]] `read()` | `hw:state` |
| Limites parados | `limits_read` | `limitacoes.read()` | `lim:state` |
| Teste com carga | `limits_test`, `limits_cancel` | `limitacoes.Runner` | `lim:test` |
| Salvar relatório | `hw_save_report(checks)` | `hwcheck.report_text` | — |
| Reiniciar na BIOS | `bios_reboot` | `shutdown /r /fw /t 5` | — |

Ver [[Otimização]], [[Eventos]].
