---
tags: [backend]
arquivos: [settings.py, cache.py, memtrim.py, single.py, tray.py, overlay.py, version.py, make_icon_webdark.py]
---
# Utilitários

| Arquivo | Função |
|---|---|
| `settings.py` | `load`/`save` de `preferences.json` (`DEFAULTS`: background, scan_minutes, last_notice, tray_tip_shown; tema e ajuda também vão aqui) |
| `tweakstore.py` | `get`/`put_once`/`set_value`/`drop` de `tweak_prev.json` (valores anteriores para o desfazer). `recording(chave)` + `remember()` (chamado pelos `_write`/`_delete` de [[tweaks.py]] e [[regtweaks.py]]) guardam o registro antes de aplicar; `restore(chave)` volta. Também guarda `removed_apps` (apps de fábrica removidos; ainda sem botão para trazer de volta) |
| `cache.py` | `get(chave, max_age)` / `put(chave, valor)` de `cache.json`: última leitura pesada (varredura de ajustes `sysscan`, ficha técnica `specs`, tipo do disco `diskkind`) para a abertura mostrar algo na hora. É só cópia: se sumir, o app lê tudo de novo |
| `memtrim.py` | `shrink()`: `EmptyWorkingSet` no próprio processo e nos filhos (WebView2). Medido: ~480 MB → ~50 MB logo depois, ~100 MB com a tela Início aberta |
| `single.py` | `acquire(wait)` (uma instância só), `focus_existing(title)` |
| `tray.py` | `class Tray` (pystray): `start`, `stop`, `notify` — modo segundo plano |
| `overlay.py` | `class Overlay` (Tk, sempre por cima) e `describe(...)`: texto/cor da temperatura no canto da tela |
| `version.py` | `VERSION`, `REPO` |
| `make_icon_webdark.py` | gera o ícone ([[Build e release]]) |
