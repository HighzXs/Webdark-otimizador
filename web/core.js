// Base da interface: ponte com o Python, eventos, rotas, tema, avisos e janela de confirmação.
let muted = false;                           // true enquanto um evento chega pra uma tela que não está aberta
const $ = (s, el = document) => (muted && el === document ? null : el.querySelector(s));
const $$ = (s, el = document) => (muted && el === document ? [] : [...el.querySelectorAll(s)]);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// tamanhos em português (vírgula decimal), igual ao Armazenamento: 200,0 GB · 35,4 MB
const fmtNum = (v, d) => v.toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
const fmt = (n) => n >= 1073741824 ? fmtNum(n / 1073741824, 1) + " GB" : n >= 1048576 ? fmtNum(n / 1048576, 1) + " MB" : n >= 1024 ? fmtNum(n / 1024, 0) + " KB" : n + " B";
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const motionEase = "cubic-bezier(.25, .8, .25, 1)";      // mesma curva do --ease-soft (theme.css)

// Telas que se atualizam sozinhas (CPU, rede, processos, disco...) param de perguntar ao Python enquanto a janela está
// minimizada ou escondida: ninguém vê o resultado e cada volta acorda o processador à toa. Vale para todo setInterval.
// Durante um jogo (Modo game, evento gm:lean) vale também com a janela aberta atrás do jogo, sem o foco.
const _setInterval = window.setInterval.bind(window);
let gmLean = false;
const idle = () => document.hidden || (gmLean && !document.hasFocus());
window.setInterval = (fn, ms, ...args) => _setInterval(typeof fn === "function" ? (...a) => { if (!idle()) fn(...a); } : fn, ms, ...args);

// Agenda `fn` para daqui a `ms`; se a janela estiver escondida nessa hora (abriu com o Windows, na bandeja), espera ela
// aparecer. Devolve a função que cancela. Serve para as leituras pesadas da abertura não rodarem com ninguém olhando.
function later(fn, ms) {
  let timer = 0, off = false;
  const seen = () => { if (!document.hidden) { document.removeEventListener("visibilitychange", seen); if (!off) fn(); } };
  timer = setTimeout(() => { if (off) return; if (document.hidden) document.addEventListener("visibilitychange", seen); else fn(); }, ms);
  return () => { off = true; clearTimeout(timer); document.removeEventListener("visibilitychange", seen); };
}

// Interpola só a apresentação dos dados já recebidos. Quem monta a tela também encerra a animação.
function animateReading(duration, paint) {
  let frame = 0;
  const start = performance.now();
  function step(now) {
    const t = reducedMotion.matches || document.hidden ? 1 : Math.min(1, (now - start) / duration);
    paint(1 - (1 - t) ** 3);
    if (t < 1) frame = requestAnimationFrame(step);
  }
  if (reducedMotion.matches || document.hidden) paint(1);
  else { paint(0); frame = requestAnimationFrame(step); }
  return () => cancelAnimationFrame(frame);
}

// ---- eventos que o Python manda (window.__emit)
const handlers = {};
window.__emit = (event, payload) => (handlers[event] || []).slice().forEach((fn) => fn(payload));
// Cada evento pertence a uma tela. Se a resposta chega depois de você trocar de aba, o handler só guarda o estado:
// sem isso, "#list" (nome repetido nas telas) pegava a lista da tela errada e desenhava por cima.
// "current" é a tela (ou aba) aberta agora.
// Dono pode ser uma lista quando duas telas usam o mesmo prefixo. "sys" não tem dono: as telas de ajustes conferem se estão abertas.
const OWNER = { bloat: "bloat", progs: "progs", start: "start", proc: "proc", scan: "files", dirs: "dirs", dups: "dups", dl: "dl",
  idle: "idleapps", cl: "clean", summary: "home", home: "home", health: "health", perf: ["power", "storage"], sec: "security", net: "net", mem: "mem", game: "game", lim: "limits", drv: "drv" };
let current = null, curPage = null, INTAB = false, SETTLE = 350;
const on = (event, fn) => {
  const owner = OWNER[event.split(":")[0]] || (event === "summary" ? "home" : null);
  (handlers[event] = handlers[event] || []).push(!owner ? fn : (p) => {
    if (Array.isArray(owner) ? owner.includes(current) : owner === current) return fn(p);
    muted = true;
    try { fn(p); } catch (e) { /* sem tela pra desenhar: o estado já foi guardado */ } finally { muted = false; }
  });
};

// ---- chamadas ao Python
const ready = new Promise((res) => {
  if (window.pywebview && window.pywebview.api) res();
  else window.addEventListener("pywebviewready", () => res());
});
const api = new Proxy({}, { get: (_, name) => async (...a) => { await ready; return window.pywebview.api[name](...a); } });
// Um método da Api que levantou erro no Python e ninguém tratou: avisa (no máximo a cada 10 s) em vez de sumir calado.
addEventListener("unhandledrejection", (e) => {
  e.preventDefault();
  console.warn("Api sem tratamento:", e.reason);
  const now = Date.now();
  if (now - (window.__rejAt || 0) < 10000) return;
  window.__rejAt = now;
  const msg = String((e.reason && e.reason.message) || e.reason || "").slice(0, 120);
  if (typeof toast === "function") toast("Algo deu errado" + (msg ? ": " + msg : "."));
});
on("error", (msg) => toast("" + msg));
// Modo game: o WebDark em repouso enquanto o jogo roda (selflean.py). Sem o foco, intervalos e animações param
// (html.gm-quiet, theme.css); ao voltar para a janela, tudo segue de onde estava.
(() => {
  const quiet = () => document.documentElement.classList.toggle("gm-quiet", gmLean && !document.hasFocus());
  on("gm:lean", (d) => { gmLean = !!(d && d.on); quiet(); });
  addEventListener("focus", quiet);
  addEventListener("blur", quiet);
})();

// ---- avisos e confirmação
// Fecha a janela de confirmação com uma saída curta. Quem chama já recebeu a resposta; se outra janela abrir
// durante a saída, openModal cancela o fechamento.
// Só existe uma janela por vez: se outra abrir por cima (ex.: aviso de administrador no meio de "Apagar?"),
// a anterior responde "cancelar" na hora, senão a Promise dela ficaria pendurada para sempre.
function openModal(html, onCancel) {
  const m = $("#modal");
  const prev = openModal.cancel;
  openModal.cancel = onCancel || null;
  if (prev) prev();
  clearTimeout(openModal.t);
  m.classList.remove("out");
  m.innerHTML = html;
  m.hidden = false;
  return m;
}
// Base das caixas: abre, liga Esc e devolve uma Promise que sempre termina (resposta, Esc, ou outra caixa por cima).
function modalBox(html, cancelValue, wire) {
  return new Promise((resolve) => {
    let ended = false;
    const key = (e) => { if (e.key === "Escape") done(cancelValue); };
    const finish = (v) => {
      if (ended) return;
      ended = true;
      document.removeEventListener("keydown", key);
      if (openModal.cancel === cancel) openModal.cancel = null;
      resolve(v);
    };
    const cancel = () => finish(cancelValue);
    const m = openModal(html, cancel);
    const done = (v) => { if (ended) return; closeModal(m); finish(v); };
    document.addEventListener("keydown", key);
    wire(m, done);
  });
}
function closeModal(m) {
  m.onclick = null;
  if (reducedMotion.matches) { m.hidden = true; return; }
  m.classList.add("out");
  clearTimeout(openModal.t);
  openModal.t = setTimeout(() => { m.hidden = true; m.classList.remove("out"); }, 180);
}
function toast(text) {
  // aviso de "precisa de administrador" vira uma pergunta com o botão pra reabrir, em vez de um recado que some
  if (/precisa de administrador/i.test(text) && !(window.INFO && window.INFO.admin)) return adminPrompt(text.replace(/^\s*/, ""));
  const e = $("#toast");
  e.textContent = text;
  e.classList.add("on");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => e.classList.remove("on"), 2600);
}
async function adminPrompt(text) {
  if (adminPrompt.open) return;
  adminPrompt.open = true;
  const yes = await confirmBox({ title: "Precisa de administrador", body: text + "\n\nO WebDark fecha e abre de novo como administrador. Quer fazer isso agora?", ok: "Reabrir como administrador" });
  adminPrompt.open = false;
  if (yes) document.getElementById("adminBtn").click();
}
// erros da tela vão para o erros.log do app (entram no relatório de bug); no máximo 20 por abertura
(() => {
  let left = 20;
  const send = (text) => { if (left-- > 0) try { window.pywebview.api.bug_jslog(String(text).slice(0, 2000)); } catch (e) { /* sem ponte */ } };
  window.addEventListener("error", (e) => send(`${e.message} (${(e.filename || "").split("/").pop()}:${e.lineno})`));
  window.addEventListener("unhandledrejection", (e) => send(`promessa: ${(e.reason && (e.reason.stack || e.reason.message)) || e.reason}`));
})();

// bodyHtml: corpo já montado em HTML (quem chama escapa o texto). Sem ele, body é texto puro.
function confirmBox({ title, body = "", bodyHtml = "", ok = "Confirmar", cancel = "Cancelar", danger = false }) {
  return modalBox(`<div class="dialog"><h3>${esc(title)}</h3><div class="body ${bodyHtml ? "html" : ""}">${bodyHtml || esc(body)}</div>
      <div class="btns"><button class="ghost" data-r="0">${esc(cancel)}</button><button class="btn ${danger ? "red" : ""}" data-r="1">${esc(ok)}</button></div></div>`, false, (m, done) => {
    m.onclick = (e) => { const r = e.target.dataset && e.target.dataset.r; if (r !== undefined) done(r === "1"); else if (e.target === m) done(false); };
    $(".btn", m).focus();
  });
}

// caixa com várias opções grandes. Devolve o id da escolhida, ou null se cancelar.
function choiceBox({ title, body = "", bodyHtml = "", options, cancel = "Cancelar" }) {
  return modalBox(`<div class="dialog"><h3>${esc(title)}</h3><div class="body ${bodyHtml ? "html" : ""}">${bodyHtml || esc(body)}</div>
      <div class="choices">${options.map((o) => `<button class="choice ${o.primary ? "primary" : ""}" data-c="${esc(o.id)}"><b>${esc(o.label)}</b><small>${esc(o.hint || "")}</small></button>`).join("")}</div>
      <div class="btns"><button class="ghost" data-r="0">${esc(cancel)}</button></div></div>`, null, (m, done) => {
    m.onclick = (e) => {
      const c = e.target.closest("[data-c]");
      if (c) return done(c.dataset.c);
      if ((e.target.dataset && e.target.dataset.r !== undefined) || e.target === m) done(null);
    };
  });
}

// caixa com texto editável (colar/copiar perfil). Devolve o texto, ou null se cancelar.
function inputBox({ title, body = "", bodyHtml = "", value = "", readonly = false, ok = "OK" }) {
  return modalBox(`<div class="dialog"><h3>${esc(title)}</h3><div class="body ${bodyHtml ? "html" : ""}">${bodyHtml || esc(body)}</div>
      <textarea id="ibox" ${readonly ? "readonly" : ""} style="width:100%;height:110px;margin-top:12px;background:var(--inset);color:var(--text);border:1px solid var(--line);border-radius:10px;padding:10px;font:12px Consolas,monospace;user-select:text">${esc(value)}</textarea>
      <div class="btns"><button class="ghost" data-r="0">Cancelar</button><button class="btn" data-r="1">${esc(ok)}</button></div></div>`, null, (m, done) => {
    const t = $("#ibox"); t.focus(); if (readonly) t.select();
    m.onclick = (e) => { const r = e.target.dataset && e.target.dataset.r; if (r === undefined) return; done(r === "1" ? t.value : null); };
  });
}

// ---- barra de atividade da lateral
let busyCount = 0;
function busy(delta) { busyCount = Math.max(0, busyCount + delta); document.getElementById("busy").classList.toggle("on", busyCount > 0); }

// ---- tema
// Só a cor de destaque e a fonte. (blur e brilho de versões antigas ficam salvos, mas o visual novo não usa.)
const THEME_DEFAULT = { accent: "#8b6cff", font: "Segoe UI" };
let theme = { ...THEME_DEFAULT };
function applyTheme(t) {
  theme = { ...THEME_DEFAULT, ...t };
  if (theme.accent === "#c6f24e") theme.accent = THEME_DEFAULT.accent;     // verde-limão antigo, salvo junto da fonte
  const r = document.documentElement.style;
  r.setProperty("--accent", theme.accent);
  r.setProperty("--on-accent", accentIsLight(theme.accent) ? "#0c0d0f" : "#ffffff");   // bolinha do interruptor ligado
  r.setProperty("--font", theme.font === "Segoe UI" ? "'Segoe UI Variable Text', 'Segoe UI', system-ui, sans-serif" : `'${theme.font}', system-ui, sans-serif`);
}
function accentIsLight(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
  if (!m) return true;
  const n = parseInt(m[1], 16), lin = (c) => { c /= 255; return c <= .03928 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4; };
  return .2126 * lin(n >> 16) + .7152 * lin((n >> 8) & 255) + .0722 * lin(n & 255) > .4;
}
let saveTimer;
function saveTheme() { clearTimeout(saveTimer); saveTimer = setTimeout(() => api.set_theme(theme), 300); }

// ---- páginas e rotas
const Pages = {};
// ---- ícones: SVG de traço único (16px, 1.6), herdam a cor do texto
const ICON = (() => {
  const P = {
    chev: '<path d="m9 6 6 6-6 6"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7"/>',
    home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/>',
    space: '<path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v6M14 11v6"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    apps: '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    speed: '<path d="M13 3 5 13.5h6L10 21l8-10.5h-6L13 3Z"/>',
    protect: '<path d="M12 3 5 6v5.5c0 4.4 2.9 8.2 7 9.5 4.1-1.3 7-5.1 7-9.5V6l-7-3Z"/><path d="M9 12h2l1-2.5 2 5 1-2.5h1"/>',
    fps: '<path d="M3.6 17.5a9 9 0 1 1 16.8 0"/><path d="m12 14 4-4.5"/><circle cx="12" cy="14.5" r="1.3"/><path d="M8 20.5h8"/>',
    input: '<circle cx="12" cy="12" r="7.5"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/><circle cx="12" cy="12" r="1.3"/>',
    system: '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5" rx=".8"/><path d="M9.5 2.5v3M14.5 2.5v3M9.5 18.5v3M14.5 18.5v3M2.5 9.5h3M2.5 14.5h3M18.5 9.5h3M18.5 14.5h3"/>',
    mem: '<rect x="2.5" y="7" width="19" height="9" rx="1.5"/><path d="M6.5 10v3M10.5 10v3M14.5 10v3M18 10v3M5 16v2.5M9 16v2.5M15 16v2.5M19 16v2.5"/>',
    net: '<path d="M2.5 9a14 14 0 0 1 19 0"/><path d="M5.6 12.4a9.5 9.5 0 0 1 12.8 0"/><path d="M8.8 15.8a5 5 0 0 1 6.4 0"/><circle cx="12" cy="19" r=".9"/>',
    storage: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 13.5h18"/><circle cx="17" cy="16.3" r=".9"/><path d="M6.5 16.3h5"/>',
    bios: '<rect x="3" y="3" width="18" height="18" rx="2"/><rect x="6.5" y="6.5" width="6" height="6" rx="1"/><path d="M16 6.5v2.5M16 12v5.5M6.5 16h6M12.5 9.5H16"/>',
    privacy: '<path d="M12 3 5 6v5.5c0 4.4 2.9 8.2 7 9.5 4.1-1.3 7-5.1 7-9.5V6l-7-3Z"/><rect x="9" y="11" width="6" height="4.8" rx="1"/><path d="M10.3 11V9.6a1.7 1.7 0 0 1 3.4 0V11"/>',
    heart: '<path d="M12 20s-7.5-4.4-7.5-10.2A4.2 4.2 0 0 1 12 7.3a4.2 4.2 0 0 1 7.5 2.5C19.5 15.6 12 20 12 20Z"/><path d="M7.5 12.5h2.2l1.3-2.6 2 4.3 1.1-1.7h2.4"/>',
    logo: '<path d="M4 18.5 9.5 5.5l3 7 2.5-4.5 5 10.5"/><path d="M4 18.5h16"/>',
    folder: '<path d="M3 7.5A1.5 1.5 0 0 1 4.5 6H9l2 2h8.5A1.5 1.5 0 0 1 21 9.5v8a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5Z"/>',
    bolt: '<path d="M13 3 5 13.5h6L10 21l8-10.5h-6L13 3Z"/>',
    help: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3Z"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"/>',
    refresh: '<path d="M20 11a8 8 0 0 0-14.6-4.5L4 8"/><path d="M4 3v5h5"/><path d="M4 13a8 8 0 0 0 14.6 4.5L20 16"/><path d="M20 21v-5h-5"/>',
    close: '<path d="M6 6l12 12M18 6 6 18"/>',
    shield: '<path d="M12 3 5 6v5.5c0 4.4 2.9 8.2 7 9.5 4.1-1.3 7-5.1 7-9.5V6l-7-3Z"/>',
    dock: '<rect x="3" y="4" width="18" height="9" rx="2"/><rect x="5" y="16" width="14" height="4" rx="2"/><path d="M9 18h.01M12 18h.01M15 18h.01"/>',
    game: '<path d="M7.5 8h9a4.5 4.5 0 0 1 4.4 5.4l-.8 3.8a2.3 2.3 0 0 1-3.9 1.1L14 16h-4l-2.2 2.3a2.3 2.3 0 0 1-3.9-1.1l-.8-3.8A4.5 4.5 0 0 1 7.5 8Z"/><path d="M8 11v3M6.5 12.5h3"/><circle cx="15.5" cy="11.5" r=".8"/><circle cx="17.3" cy="13.4" r=".8"/>',
    wmin: '<path d="M6 12.5h12"/>',
    wmax: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
    wrestore: '<rect x="5" y="8.5" width="10.5" height="10.5" rx="2"/><path d="M8.5 5.5h8a2 2 0 0 1 2 2v8"/>',
    pin: '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M9.5 4.5v15"/><path d="m13.5 10 2 2-2 2"/>',
    unpin: '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M9.5 4.5v15"/><path d="m15.5 10-2 2 2 2"/>',
  };
  return (k, cls = "ico") => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[k] || ""}</svg>`;
})();

// Menu: [id, rótulo, ícone, telas]. Um item com "telas" junta telas parecidas: elas viram a fileira no alto (subnav).
// "-" = fio antes dos itens do fim.
const NAV = [
  ["home", "Início"],
  ["jogos", "Jogos", "game", ["gamemode", "fps", "input"]],
  ["sys", "Sistema", "system", ["system", "mem", "privacy"]],
  ["net", "Rede"],
  ["clean", "Limpeza", "space", ["space", "storage"]],
  ["apps", "Apps"],
  ["health", "Saúde", "heart", ["protect", "bios"]],
  ["dock", "Dock"],
  "-",
  ["help", "Ajuda"], ["settings", "Configurações"],
];
// nome de cada tela (a pesquisa e o Início usam)
const NAV_ITEMS = [["home", "Início"], ["gamemode", "Modo game"], ["fps", "FPS"], ["input", "Input Lag"], ["system", "Sistema"], ["mem", "Memória"],
  ["privacy", "Privacidade"], ["net", "Rede"], ["space", "Limpeza"], ["storage", "Armazenamento"], ["apps", "Apps"], ["protect", "Saúde"], ["bios", "BIOS"],
  ["dock", "Dock"], ["help", "Ajuda"], ["settings", "Configurações"]];
const groupOf = (id) => NAV.find((n) => Array.isArray(n) && n[3] && n[3].includes(id));
const pageLabel = (id) => (NAV_ITEMS.find((n) => n[0] === id) || ["", ""])[1];
const lastIn = {};                                       // grupo -> última tela aberta nele
function go(id, tab) {
  const prev = curPage && Pages[curPage];
  if (prev && prev.unmount) prev.unmount();
  const page = Pages[id] || Pages._soon(id);
  curPage = current = id;
  SETTLE = prev ? 350 : 900;                 // as telas esperam a entrada acabar antes de pedir leituras pesadas ao Python (abertura: 0,9 s)
  const group = groupOf(id);
  if (group) lastIn[group[0]] = id;
  $$("#nav button, #navfix button").forEach((b) => b.classList.toggle("on", b.dataset.id === (group ? group[0] : id)));
  setCrumb();
  const main = $("#main");
  const subnav = group ? `<div class="subnav" role="navigation" aria-label="${group[1]}">${group[3].map((p) =>
    `<button data-go="${p}" class="${p === id ? "on" : ""}" ${p === id ? 'aria-current="page"' : ""}>${pageLabel(p)}</button>`).join("")}</div>` : "";
  main.innerHTML = `${subnav}<section class="page ${prev ? "page-enter" : "page-launch"}"></section>`;
  $$(".subnav button", main).forEach((b) => (b.onclick = () => { if (b.dataset.go !== curPage) go(b.dataset.go); }));
  const el = $(".page", main);
  if (page.mount) page.mount(el, tab);
  if (page.show && !page.tabs) page.show(el);
  if (typeof helpRefresh === "function") helpRefresh();
}

// Caminho na barra de topo: grupo / tela / aba
function setCrumb(tabLabel) {
  const group = groupOf(curPage), name = pageLabel(curPage);
  const parts = [group && group[1] !== name ? group[1] : "", name].filter(Boolean).map(esc);
  if (tabLabel) parts.push(esc(tabLabel));
  const el = document.getElementById("crumb");
  if (el) el.innerHTML = parts.map((p, i) => (i === parts.length - 1 ? `<b>${p}</b>` : `<span>${p}</span>`)).join("<i>/</i>");
}

// Tela com abas: junta telas que servem pro mesmo fim. Cada aba é uma tela com mount/show/unmount próprios.
// Os textos de cabeçalho (head) viram só a legenda da aba, porque o título fica na tela-mãe.
function makeGroup(title, sub, tabs) {
  const impl = (k) => (tabs.find((t) => t[0] === k) || tabs[0])[2];
  let tab = tabs[0][0], motion, tabLayout;
  function positionMarker(bar) {
    const selected = $(".chip.on", bar), line = $(".tab-marker", bar);
    line.style.transform = `translateX(${selected.offsetLeft}px)`;
    line.style.width = `${selected.offsetWidth}px`;
  }
  function open(k, initial = false) {
    const body = $("#tabbody");
    const bar = body.previousElementSibling;
    const buttons = $$("[data-tab]", bar);
    const direction = Math.sign(tabs.findIndex((t) => t[0] === k) - tabs.findIndex((t) => t[0] === tab));
    motion?.cancel();
    if (!initial) impl(tab).unmount?.();
    tab = k; current = k;
    setCrumb((tabs.find((t) => t[0] === k) || tabs[0])[1]);
    buttons.forEach((b) => {
      const selected = b.dataset.tab === k;
      b.classList.toggle("on", selected);
      if (selected) b.setAttribute("aria-current", "true");
      else b.removeAttribute("aria-current");
    });
    $(".tab-marker", bar).classList.toggle("moving", !initial);
    positionMarker(bar);
    body.innerHTML = "";
    const t = impl(k);
    INTAB = true;
    try { if (t.mount) t.mount(body); } catch (e) { console.error("mount", k, e); } finally { INTAB = false; }   // se o mount quebrar, o show ainda roda e recarrega a aba
    if (t.show) t.show(body);
    if (!initial && !reducedMotion.matches) {
      motion = body.animate([
        { opacity: .5, translate: `${direction * 16}px 0` },
        { opacity: 1, translate: "0 0" },
      ], { duration: 480, easing: motionEase });
    }
    if (typeof helpRefresh === "function") helpRefresh();
  }
  return {
    tabs,
    mount(el, want) {
      if (want && tabs.some((t) => t[0] === want)) tab = want;
      el.innerHTML = `<div><h1>${title}</h1><div class="muted">${sub}</div></div>
        <div class="tabs group-tabs">${tabs.map(([id, label]) => `<button class="chip" data-tab="${id}">${label}</button>`).join("")}<i class="tab-marker" aria-hidden="true"></i></div><div id="tabbody" class="tabbody"></div>`;
      $$("[data-tab]", el).forEach((b) => (b.onclick = () => open(b.dataset.tab)));
      open(tab, true);
      const bar = $(".group-tabs", el);
      if (window.ResizeObserver) {
        tabLayout = new ResizeObserver(() => positionMarker(bar));
        $$("[data-tab]", bar).forEach((b) => tabLayout.observe(b));
      }
    },
    unmount() { motion?.cancel(); tabLayout?.disconnect(); impl(tab).unmount?.(); },
    info(i) { const t = impl(tab); if (t.info) t.info(i); },
  };
}

// ---- dock (menu): estreito com ícones; abre por cima da tela ao passar o mouse ou com o teclado; dá para fixar aberto.
function dockSetup() {
  const app = $("#app"), dock = $("#dock"), pin = $("#dockpin");
  if (!dock) return;
  let tOpen, tClose;
  const setOpen = (on) => { dock.classList.toggle("open", on); app.classList.toggle("dock-open", on); };
  dock.addEventListener("mouseenter", () => { clearTimeout(tClose); tOpen = setTimeout(() => setOpen(true), 90); });
  dock.addEventListener("mouseleave", () => { clearTimeout(tOpen); tClose = setTimeout(() => setOpen(false), 160); });
  dock.addEventListener("focusin", () => setOpen(true));
  dock.addEventListener("focusout", (e) => { if (!dock.contains(e.relatedTarget)) setOpen(false); });
  const paintPin = (on) => {
    app.classList.toggle("pinned", on);
    pin.classList.toggle("on", on);
    pin.setAttribute("aria-pressed", on ? "true" : "false");
    pin.title = on ? "Deixar o menu recolher" : "Manter o menu aberto";
    pin.innerHTML = ICON(on ? "unpin" : "pin") + `<span class="lbl">${on ? "Recolher o menu" : "Manter aberto"}</span>`;
  };
  // A coluna do menu muda de largura de uma vez (um layout só) e a tela desliza até o lugar novo com transform.
  // Antes o grid animava grid-template-columns: a página inteira era refeita a cada quadro por 340 ms.
  const slideStage = (change) => {
    const stage = $(".stage", app);
    const x0 = stage && !reducedMotion.matches ? stage.getBoundingClientRect().left : null;
    change();
    if (x0 === null) return;
    const dx = x0 - stage.getBoundingClientRect().left;
    if (Math.abs(dx) > 1) stage.animate([{ translate: `${dx}px 0` }, { translate: "0 0" }], { duration: 340, easing: motionEase });
  };
  let pinned = localStorage.getItem("wd-dock-pinned") === "1";
  paintPin(pinned);
  pin.onclick = () => {
    pinned = !pinned;
    localStorage.setItem("wd-dock-pinned", pinned ? "1" : "0");
    slideStage(() => { paintPin(pinned); if (!pinned) setOpen(false); });
  };
  for (const n of ["#nav", "#navfix"]) $(n).addEventListener("click", (e) => { if (e.target.closest("button") && !pinned) setOpen(false); });
}

// ---- moldura própria: minimizar, maximizar, fechar, arrastar pela barra de topo e redimensionar pelas bordas (winframe.py)
function frameSetup() {
  const min = $("#wmin"), max = $("#wmax"), close = $("#wclose"), crumb = $("#crumb");
  if (!min) return;
  min.innerHTML = ICON("wmin");
  close.innerHTML = ICON("close");
  const paintMax = (on) => {
    document.documentElement.classList.toggle("max", on);
    max.innerHTML = ICON(on ? "wrestore" : "wmax");
    max.title = on ? "Restaurar" : "Maximizar";
    max.setAttribute("aria-label", max.title);
    crumb.classList.toggle("pywebview-drag-region", !on);       // maximizada não arrasta (como no Windows sem moldura)
  };
  paintMax(false);
  let minW = 980, minH = 640;                                       // em pixels lógicos até o Python dizer o mínimo real
  api.win_rect().then((r) => { if (r && r.minw) { minW = r.minw / (window.devicePixelRatio || 1); minH = r.minh / (window.devicePixelRatio || 1); } }).catch(() => {});
  const toggle = async () => paintMax(!!(await api.win_max()));
  min.onclick = () => api.win_min();
  max.onclick = toggle;
  close.onclick = () => api.win_close();
  crumb.addEventListener("dblclick", toggle);
  // bordas: a página acompanha o mouse e manda a posição nova; uma chamada por vez para não engasgar
  $$(".grip").forEach((g) => g.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    g.setPointerCapture(e.pointerId);
    const dpr = window.devicePixelRatio || 1, edge = g.dataset.edge;
    const r0 = { x: window.screenX * dpr, y: window.screenY * dpr, w: window.outerWidth * dpr, h: window.outerHeight * dpr };
    const sx = e.screenX * dpr, sy = e.screenY * dpr;
    let want = null, sending = false;
    const send = async () => {
      if (sending || !want) return;
      sending = true;
      const r = want; want = null;
      try { await api.win_place(Math.round(r.x), Math.round(r.y), Math.round(r.w), Math.round(r.h)); } finally { sending = false; if (want) send(); }
    };
    const move = (ev) => {
      const dx = ev.screenX * dpr - sx, dy = ev.screenY * dpr - sy, r = { ...r0 };
      if (edge.includes("e")) r.w = r0.w + dx;
      if (edge.includes("s")) r.h = r0.h + dy;
      if (edge.includes("w")) { r.w = r0.w - dx; r.x = r0.x + dx; }
      if (edge.includes("n")) { r.h = r0.h - dy; r.y = r0.y + dy; }
      const mw = minW * dpr, mh = minH * dpr;                       // mesmo mínimo do Python (winframe.Frame._min: cabe na tela)
      if (r.w < mw) { if (edge.includes("w")) r.x -= mw - r.w; r.w = mw; }
      if (r.h < mh) { if (edge.includes("n")) r.y -= mh - r.h; r.h = mh; }
      want = r; send();
    };
    const up = () => { g.removeEventListener("pointermove", move); g.removeEventListener("pointerup", up); g.removeEventListener("pointercancel", up); };
    g.addEventListener("pointermove", move);
    g.addEventListener("pointerup", up);
    g.addEventListener("pointercancel", up);
  }));
}

// RAM: depois de 60 s sem mexer no app, ou quando a janela é escondida/minimizada, o Python devolve ao Windows a memória
// de reserva (webapi.shrink_self -> memtrim.py). Em uso a página puxa de volta só o que precisa (medido: ~480 MB -> ~100 MB).
(() => {
  let last = performance.now(), done = false;
  const touch = () => { last = performance.now(); done = false; };
  ["pointermove", "pointerdown", "keydown", "wheel"].forEach((e) => addEventListener(e, touch, { passive: true, capture: true }));
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) setTimeout(() => { if (document.hidden) api.shrink_self(); }, 4000);
    else api.win_refresh();      // voltou à vista (bandeja, abrir o .exe de novo): cantos arredondados e sem "layered" (winframe.refresh)
  });
  setInterval(() => { if (!done && !document.hidden && performance.now() - last > 60000) { done = true; api.shrink_self(); } }, 15000);
})();

// o que vem depois do "-" (Ajuda, Configurações) fica preso no pé do menu (#navfix): nunca some quando a janela é baixa
function drawNav() {
  const cut = NAV.indexOf("-"), here = (groupOf(curPage) || [curPage])[0];
  const navHtml = (list) => list.map((n) =>
    `<button data-id="${n[0]}" aria-label="${n[1]}" class="${n[0] === here ? "on" : ""}">${ICON(n[2] || n[0])}<span class="lbl">${n[1]}</span></button>`).join("");
  $("#nav").innerHTML = navHtml(NAV.slice(0, cut));
  $("#navfix").innerHTML = navHtml(NAV.slice(cut + 1));
}

async function boot() {
  $("#app").classList.add("app-launch");
  drawNav();
  for (const n of ["#nav", "#navfix"]) $(n).onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const item = NAV.find((x) => x[0] === b.dataset.id);
    go(item[3] ? lastIn[item[0]] || item[3][0] : item[0]);
  };
  dockSetup();
  frameSetup();
  go("home");
  const info = await api.info();
  window.INFO = info;
  applyTheme(info.theme || {});
  $("#ver").textContent = "v" + info.version;
  const pc = $("#pcname");
  pc.textContent = (info.pc || "Este PC") + (info.admin ? " · administrador" : "");
  pc.classList.toggle("adm", !!info.admin);
  if (!info.admin) {
    const b = $("#adminBtn");
    b.hidden = false;
    b.onclick = async () => {
      b.disabled = true;
      toast("Confirme o aviso do Windows… esta janela fecha sozinha e abre de novo como administrador.");
      const ok = await api.relaunch_admin();
      if (!ok) { b.disabled = false; toast("Você recusou o pedido do Windows. Sem administrador, parte das funções fica travada."); }
    };
  }
  if (Pages[curPage] && Pages[curPage].info) Pages[curPage].info(info);
  if (info.news) newsBox(info.news);
}
async function newsBox(n) {
  const body = n.groups.map(([t, items]) => `<b class="h">${esc(t)}</b><ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>`).join("");
  await modalBox(`<div class="dialog"><h3>Novidades da versão ${esc(n.version)}</h3><div class="body html news">${body}</div>
      <div class="btns"><button class="btn" data-r="1">Entendi</button></div></div>`, false, (m, done) => {
    m.onclick = (e) => { if (e.target.dataset.r || e.target === m) done(true); };
    $(".btn", m).focus();
  });
  api.news_seen();
}
