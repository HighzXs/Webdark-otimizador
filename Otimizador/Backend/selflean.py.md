---
tags: [backend]
arquivo: selflean.py
---
# selflean.py: o WebDark em repouso durante o jogo

`SelfLean(emit)` é criado na [[webapi.py]] e passado ao [[gamemode.py]] como `lean`. `attach(window, frame)` no `Api.attach`. O Modo game chama `start()` com o jogo confirmado e `stop()` no fim.

- Thread `selflean`, a cada 1 s enquanto ativo. Janela em uso (visível, não minimizada, na frente): tudo normal. Fora de uso: `_heavy(True)` = `CoreWebView2.MemoryUsageTargetLevel = Low` + processos `msedgewebview2.exe` filhos com prioridade abaixo do normal, prioridade de memória 2, EcoQoS + ignorar timer fino (`eco(pid, on, timer=True)`, bit 0x4; no Windows 10 cai para só EcoQoS) e `EmptyWorkingSet`. O processo do Python só ganha `ignore_timer` (sem EcoQoS: vigia de temperatura e Modo game no ritmo normal). Motivo: com o ajuste global de timer ligado, o 1 ms do WebView2 valeria para o PC todo durante o jogo.
- Janela escondida (bandeja): `_sleep()` = `TrySuspendAsync` (só se o controle WebView2 não está visível). O WebView2 volta sozinho ao aparecer; `_wake()` chama `Resume` e entrega os avisos guardados.
- `held(evento, dados)`: o `Api._emit` pergunta antes de chamar `evaluate_js` (que esperaria para sempre com a página suspensa). Guarda o último de cada evento e todos os `gm:toast`.
- Emite `gm:lean {on}`: o [[core.js]] para os `setInterval` e põe `html.gm-quiet` (animações pausadas, theme.css) enquanto a janela não tem o foco.
- Acesso ao WebView2: `window.native.browser.webview` (pywebview 5/6, edgechromium), na thread da janela via `Invoke(Action)`. Se não achar, só pula essa parte.
- Nada é gravado: se o WebDark fechar, os processos dele vão junto. `shutdown()` acorda a página antes de fechar.
