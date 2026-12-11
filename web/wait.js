// Tela de espera das verificações (Apps, Duplicados, Downloads antigos, Arquivos grandes, Jogos, Saúde, BIOS).
// Mesmo jeito da Limpeza (scanWait em pages3.js), mas para leituras que não têm porcentagem: barra que anda, relógio,
// a etapa de agora e a lista de etapas (marcadas pelo Python com eventos <tela>:stage), contador quando há,
// e linhas-fantasma no formato da lista que vai chegar. Depois de uns segundos explica por que demora.
//
// const W = workWait({ id, title, sub, steps: [[chave, "Rótulo"], …], rows: 6, slow: "texto", compact: false });
// W.put(box)      desenha em box se ainda não está lá (não reinicia as animações a cada aviso) e religa o relógio
// W.start()       começa do zero (etapa 1, 0:00)          W.step(chave)   passa para a etapa (as anteriores ficam feitas)
// W.set({ note, count, pct })   detalhe da etapa: texto, contador e porcentagem real (null = barra que anda)
// W.stop()        para o relógio (a tela some no próximo paint da página)
function workWait(o) {
  const solo = !(o.steps && o.steps.length);         // sem etapas: a linha "Agora" só aparece quando há detalhe
  const steps = solo ? [["", o.title]] : o.steps;
  const W = { t0: 0, at: 0, timer: 0, note: "", count: "", pct: null, on: false };
  const clock = (ms) => { const s = Math.max(0, Math.floor(ms / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  const root = () => document.getElementById(o.id);
  const el = (k) => { const r = root(); return r && r.querySelector(`[data-w=${k}]`); };
  const label = () => W.note || steps[W.at][1];
  const slowAfter = o.slowAfter || 8000;

  function stepsHtml() {
    return steps.map(([, t], i) => `<li class="${i < W.at ? "done" : i === W.at ? "now" : ""}"><i></i><span>${esc(t)}</span><b>${i < W.at ? "feito" : ""}</b></li>`).join("");
  }
  W.html = () => {
    const pct = W.pct == null ? null : Math.max(0, Math.min(100, Math.round(W.pct)));
    const ghosts = o.compact ? "" : `<div class="ww-ghost" aria-hidden="true">${'<div class="ww-g"><i></i><span></span><b></b></div>'.repeat(o.rows || 5)}</div>`;
    return `<div class="ww${o.compact ? " compact" : ""}" id="${o.id}" role="status">
      <div class="ww-head"><span class="ww-spin" aria-hidden="true"></span>
        <div class="ww-t"><b>${esc(o.title)}</b>${o.sub ? `<span class="muted">${esc(o.sub)}</span>` : ""}</div>
        <span class="ww-time muted" data-w="time" title="Tempo desde o começo">${W.t0 ? clock(Date.now() - W.t0) : "0:00"}</span></div>
      <div class="wait-bar ww-bar${pct == null ? " ind" : ""}" data-w="pbar" role="progressbar" aria-label="${esc(o.title)}" aria-valuemin="0" aria-valuemax="100"${pct == null ? "" : ` aria-valuenow="${pct}"`}>
        <i data-w="bar" style="${pct == null ? "" : `width:${pct}%`}"></i></div>
      <div class="ww-now" data-w="now" ${solo && !W.note && !W.count ? "hidden" : ""}><span aria-live="polite"><span class="muted">Agora:</span> <b data-w="name">${esc(label())}</b></span><span class="muted" data-w="count">${esc(W.count)}</span></div>
      <div class="ww-slow muted" data-w="slow" ${W.t0 && Date.now() - W.t0 > slowAfter ? "" : "hidden"}>${esc(o.slow || "Ainda trabalhando. Algumas leituras do Windows demoram mais em PCs com muita coisa instalada.")}</div>
      ${steps.length > 1 ? `<ol class="wait-list ww-steps" data-w="list">${stepsHtml()}</ol>` : ""}
      ${ghosts}
    </div>`;
  };
  function tick() {
    const t = el("time");
    if (!t) return;
    const ms = Date.now() - W.t0;
    t.textContent = clock(ms);
    const s = el("slow");
    if (s && s.hidden && ms > slowAfter) s.hidden = false;
  }
  function paint() {
    if (!root()) return;
    const n = el("name"); if (n) n.textContent = label();
    const c = el("count"); if (c) c.textContent = W.count;
    const nw = el("now"); if (nw) nw.hidden = solo && !W.note && !W.count;
    const l = el("list"); if (l) l.innerHTML = stepsHtml();
    const pb = el("pbar"), b = el("bar");
    if (pb && b) {
      if (W.pct == null) { pb.classList.add("ind"); b.style.width = ""; pb.removeAttribute("aria-valuenow"); }
      else {
        const p = Math.max(0, Math.min(100, Math.round(W.pct)));
        if (pb.classList.contains("ind")) { pb.classList.remove("ind"); b.style.transition = "none"; b.style.width = "0%"; void b.offsetWidth; b.style.transition = ""; }
        b.style.width = p + "%"; pb.setAttribute("aria-valuenow", p);
      }
    }
  }
  W.start = () => { W.t0 = Date.now(); W.at = 0; W.note = ""; W.count = ""; W.pct = null; W.on = true; paint(); W.resume(); };
  W.resume = () => { if (!W.on) return; clearInterval(W.timer); W.timer = setInterval(tick, 500); tick(); };
  W.stop = () => { W.on = false; clearInterval(W.timer); W.timer = 0; };
  W.step = (key) => {
    const i = steps.findIndex((s) => s[0] === key);
    if (i < 0 || i < W.at) return;                 // aviso atrasado de uma etapa que já passou
    if (i > W.at) { W.note = ""; W.count = ""; W.pct = null; }
    W.at = i; paint();
  };
  W.set = (d) => {
    if ("note" in d) W.note = d.note || "";
    if ("count" in d) W.count = d.count || "";
    if ("pct" in d) W.pct = d.pct;
    paint();
  };
  W.put = (box) => {
    if (!box) return;
    if (!root() || !box.contains(root())) box.innerHTML = W.html();
    W.resume();
  };
  return W;
}

// O resultado entra deslizando (as primeiras linhas uma depois da outra), em vez de trocar de uma vez.
function revealList(box) {
  if (!box || reducedMotion.matches) return;
  box.classList.remove("ww-in"); void box.offsetWidth; box.classList.add("ww-in");
  clearTimeout(box._wwIn); box._wwIn = setTimeout(() => box.classList.remove("ww-in"), 900);
}

// "Atualizar" com a lista já na tela: ela continua visível (mais apagada, sem clique) e uma faixa anda no topo do cartão.
function refreshing(card, on) { if (card) card.classList.toggle("ww-refresh", !!on); }

// Fim de um caminho para a linha "Agora:" (as duas últimas pastas), sem o começo que muda pouco.
const pathTail = (p) => { const parts = (p || "").split("\\").filter(Boolean); return (parts.length > 2 ? "…\\" : "") + parts.slice(-2).join("\\"); };
const nBR = (n) => Math.round(n || 0).toLocaleString("pt-BR");

// Erro numa leitura longa: o Python só manda o evento "error" (sem dizer de qual tela; webapi._thread), e a resposta
// da leitura nunca chega. Quem está esperando para de esperar e mostra isto, com "Tentar de novo" (data-a="retry").
// Se a resposta chegar depois mesmo assim, ela entra normalmente.
const failBox = (what, msg, retry = true) => `<div class="empty"><div><b>Não consegui ${esc(what)}.</b>
  ${msg ? `<div class="muted" style="margin-top:6px;max-width:520px;overflow-wrap:anywhere">${esc(String(msg).slice(0, 300))}</div>` : ""}
  ${retry ? '<button class="ghost" data-a="retry" style="margin-top:14px">Tentar de novo</button>' : ""}</div></div>`;
