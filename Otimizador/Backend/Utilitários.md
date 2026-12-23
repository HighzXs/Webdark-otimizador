---
tags: [backend]
arquivos: [jsonfile.py, settings.py, cache.py, memtrim.py, single.py, abertura.py, tray.py, overlay.py, version.py, make_icon_webdark.py, registros.py]
---
# Utilitários

| Arquivo | Função |
|---|---|
| `jsonfile.py` | `JsonFile(caminho)`: `load`, `save` e `edit()` (ler, mudar e gravar numa vez só). Grava num temporário e troca, com trava entre as threads; arquivo estragado vira `<nome>.estragado-<hora>` ao lado. Usado por `settings.py`, `tweakstore.py` e [[svcopt.py]]. Arquivo que não dá para refazer deve usar isto. Testes em `tests/test_jsonfile.py` |
| `settings.py` | `load`/`save` de `preferences.json` (`DEFAULTS`: background, scan_minutes, last_notice, tray_tip_shown; tema e ajuda também vão aqui) |
| `registros.py` | `juntar()`: na abertura, passa os valores antigos que a beta guardou na pasta dela para o arquivo comum (ver [[betaswap.py]]). O valor do normal vale mais |
| `tweakstore.py` | `get`/`put_once`/`set_value`/`add_to_list`/`drop` de `tweak_prev.json` (valores anteriores para o desfazer). `recording(chave)` + `remember()` (chamado pelos `_write`/`_delete` de [[tweaks.py]] e [[regtweaks.py]]) guardam o registro antes de aplicar; `restore(chave)` volta. Se não der para guardar o valor antigo, `put_once`/`remember` levantam `OSError` e o ajuste não é aplicado. Também guarda `removed_apps` (apps de fábrica removidos; ainda sem botão para trazer de volta) |
| `cache.py` | `get(chave, max_age)` / `put(chave, valor)` de `cache.json`: última leitura pesada (varredura de ajustes `sysscan`, ficha técnica `specs`, tipo do disco `diskkind`) para a abertura mostrar algo na hora. É só cópia: se sumir, o app lê tudo de novo |
| `memtrim.py` | `shrink()`: `EmptyWorkingSet` no próprio processo e nos filhos (WebView2). Medido: ~480 MB → ~50 MB logo depois, ~100 MB com a tela Início aberta |
| `single.py` | uma instância só e conversa entre processos: `acquire(wait)`, `take(wait)` (pede a vez), `release`, `announce(admin)`, `listen(show, leave)`, `admin_running`, `ask_show`, `focus_existing(title)`. Ver [[webapp.py]] |
| `abertura.py` | `prepare(argv, title)`: decide antes da janela se instala, pede administrador, muda de pasta ou cede a vez. Ver [[webapp.py]] |
| `tray.py` | `class Tray` (pystray): `start`, `stop`, `notify` — modo segundo plano |
| `overlay.py` | `class Overlay` (Tk, sempre por cima) e `describe(...)`: texto/cor da temperatura no canto da tela |
| `version.py` | `VERSION`, `REPO` |
| `make_icon_webdark.py` | gera o ícone ([[Build e release]]) |
