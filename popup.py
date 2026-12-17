"""Pop-up no lado direito da tela: "quer otimizar o PC?". Não rouba o foco do jogo (WS_EX_NOACTIVATE).

Sem resposta ele some em 15 s e nada é feito. A resposta chega em `on_answer(exes_marcados, automatico)`.
"""
import ctypes
import html
import os
import threading
from ctypes import wintypes

import webview

TITLE = "WebDark otimizar"
WIDTH = 360
SECONDS = 15
RESULT_SECONDS = 8

_PAGE = """<!doctype html><meta charset="utf-8"><style>
*{box-sizing:border-box;margin:0;padding:0}
body{font:14px "Segoe UI",sans-serif;background:#15171b;color:#e8eaed;padding:16px;user-select:none;overflow:hidden}
h1{font-size:15px;font-weight:600}p{color:#9aa0a8;font-size:12.5px;margin-top:4px}
.list{margin:10px 0;max-height:228px;overflow:auto}
label,.li{display:flex;gap:9px;align-items:center;padding:6px 0;border-bottom:1px solid #262a31}
label b,.li b{font-weight:500;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
span.n{color:#9aa0a8;font-size:12.5px}
input{width:16px;height:16px;accent-color:#c6f052}
.auto{border:0;font-size:12.5px;color:#9aa0a8}
.btns{display:flex;gap:8px;margin-top:10px}
button{font:inherit;border:0;border-radius:99px;height:34px;padding:0 16px;cursor:pointer;background:#262a31;color:#e8eaed}
button.go{background:#c6f052;color:#12140f;font-weight:600;flex:1}
.bar{position:fixed;left:0;bottom:0;height:3px;background:#c6f052;width:100%;transition:width 1s linear}
</style>__BODY__<div class="bar" id="bar"></div><script>
let left = __SECONDS__, total = left, held = false;
const api = () => window.pywebview.api;
document.body.onpointerdown = () => { held = true; document.getElementById("bar").style.display = "none"; };
setInterval(() => { if (held) return; left--; document.getElementById("bar").style.width = (left * 100 / total) + "%";
  if (left <= 0) api().close(); }, 1000);
function go() { const x = [...document.querySelectorAll("[data-exe]:checked")].map((i) => i.dataset.exe);
  api().ok(x, document.getElementById("auto").checked); }
</script>"""


def _size(row):
    mb = row["ram_mb"]
    text = f"{mb / 1024:.1f} GB".replace(".", ",") if mb >= 1024 else f"{mb:.0f} MB" if mb else "janela"
    if row.get("gpu", 0) >= 5:
        text += f" · GPU {row['gpu']:.0f}%"
    return text


def ask_page(rows, deny, auto, game=True):
    """rows: [{exe, name, ram_mb, gpu}]. Vem tudo marcado, menos o que você já desmarcou (e VPN)."""
    items = "".join(
        f'<label><input type="checkbox" data-exe="{html.escape(r["exe"], True)}"{"" if r["exe"] in deny or "vpn" in r["exe"] or "ksde" in r["exe"] else " checked"}>'
        f'<b>{html.escape(r["name"])}</b><span class="n">{_size(r)}</span></label>' for r in rows)
    note = "Desmarque o que quer manter. Reabro depois do jogo." if game else "Desmarque o que quer manter. Não reabro sozinho."
    body = (f"<h1>Otimizar o PC{' para o jogo' if game else ''}?</h1><p>{note}</p>"
            f'<div class="list">{items}</div>'
            f'<label class="auto"><input type="checkbox" id="auto"{" checked" if auto else ""}>'
            "Da próxima vez, fechar sem perguntar</label>"
            '<div class="btns"><button class="go" onclick="go()">Otimizar</button>'
            '<button onclick="api().close()">Agora não</button></div>')
    return _PAGE.replace("__BODY__", body).replace("__SECONDS__", str(SECONDS))


def done_page(rows, free_pct):
    if rows:
        items = "".join(f'<div class="li"><b>{html.escape(r["name"])}</b><span class="n">{_size(r)}</span></div>' for r in rows)
        body = f'<h1>PC otimizado</h1><p>Fechei para o jogo. RAM livre agora: {free_pct}%.</p><div class="list">{items}</div>'
    else:
        body = f"<h1>Nada para fechar</h1><p>RAM livre: {free_pct}%. Não mexi em nada.</p>"
    return _PAGE.replace("__BODY__", body).replace("__SECONDS__", str(RESULT_SECONDS))


def _no_focus():
    u = ctypes.windll.user32
    hwnd = u.FindWindowW(None, TITLE)
    pid = wintypes.DWORD()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not hwnd or pid.value != os.getpid():
        return
    style = u.GetWindowLongW(hwnd, -20)
    u.SetWindowLongW(hwnd, -20, style | 0x08000000 | 0x00000080 | 0x00000008)     # NOACTIVATE, TOOLWINDOW, TOPMOST


class _Bridge:
    def __init__(self, owner):
        self._owner = owner

    def ok(self, exes, auto):
        answer = self._owner._answer
        self._owner.close()
        if answer:
            threading.Thread(target=answer, args=(list(exes or []), bool(auto)), daemon=True).start()

    def close(self):
        self._owner.close()


class Popup:
    def __init__(self):
        self._win, self._answer = None, None
        self._lock = threading.Lock()

    def show(self, page, rows, on_answer=None):
        self.close()
        height = min(max(rows, 1), 6) * 38 + (210 if on_answer else 140)     # inclui ~40 px que a moldura come
        try:
            screen = webview.screens[0]
            place = dict(x=screen.width - WIDTH - 16, y=max(16, (screen.height - height) // 2))
        except Exception:
            place = {}
        with self._lock:
            self._answer = on_answer
            win = webview.create_window(TITLE, html=page, js_api=_Bridge(self), width=WIDTH, height=height, frameless=True,
                                        on_top=True, resizable=False, focus=False, easy_drag=False,
                                        background_color="#15171b", **place)
            self._win = win
        win.events.shown += _no_focus

    def close(self):
        with self._lock:
            win, self._win = self._win, None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass
