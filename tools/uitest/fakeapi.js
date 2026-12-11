// Api falsa para testar a interface sem Windows. Carregada antes do core.js (addInitScript).
// Cada arquivo em mocks/ registra respostas: MOCK.nome = (args..) => valor  (ou valor fixo).
// Para avisos do Python use emit("evento", dados, atrasoMs). Método sem mock devolve null e é anotado em __unmocked.
(() => {
  const MOCK = (window.MOCK = window.MOCK || {});
  window.__unmocked = new Set();
  window.__calls = [];
  const SLOW = window.__API_SLOW || 1;            // multiplica os atrasos (teste de Windows lento)
  window.emit = (ev, data, ms = 0) => setTimeout(() => window.__emit && window.__emit(ev, data), ms * SLOW);
  const api = new Proxy({}, { get: (_, name) => async (...a) => {
    window.__calls.push(name);
    const m = MOCK[name];
    if (m === undefined) { window.__unmocked.add(name); return null; }
    const v = typeof m === "function" ? await m(...a) : m;
    await new Promise((r) => setTimeout(r, (window.__API_DELAY || 20) * SLOW));
    return v === undefined ? null : JSON.parse(JSON.stringify(v));
  } });
  window.pywebview = { api };
  window.addEventListener("DOMContentLoaded", () => window.dispatchEvent(new Event("pywebviewready")));
})();
