// Recomendações: opt-in e histórico em Configurações, cartão no Início e aviso pequeno no canto.
// Backend: usage.py (observa) e recs.py (dicas); Api usage_*, rec_*.

// Aviso de privacidade antes de ligar a observação (Configurações e Início usam o mesmo).
async function rcConsent() {
  return confirmBox({
    title: "Observar como você usa o PC?",
    body: "O WebDark vai anotar, a cada 30 segundos, qual programa está na sua frente e quanta memória e processador cada programa gasta.\n\n" +
      "Guardo só o nome do programa (por exemplo spotify.exe) e números. Não guardo título de janela, o que você digita, arquivos nem sites.\n" +
      "Tudo fica em um arquivo neste PC e nunca é enviado. Você pode desligar e apagar o histórico em Configurações.\n\n" +
      "Com o tempo, o WebDark sugere fechar o que pesa enquanto você joga e tirar da inicialização o que você quase não usa.",
    ok: "Ligar observação",
  });
}

// ================================================================ Configurações
(() => {
  const orig = Pages.settings.mount;
  Pages.settings.mount = async function (el) {
    await orig.call(this, el);
    const wrap = $(".scroll .tw-wrap", el) || $(".scroll", el);
    if (!wrap) return;
    const box = document.createElement("section");
    box.className = "tw-grp";
    box.id = "rc-box";
    wrap.appendChild(box);
    let S = null, openTop = false;

    const days = (n) => (n < 1 ? "menos de 1 dia" : n < 1.5 ? "1 dia" : `${Math.floor(n)} dias`);
    const paint = () => {
      if (!S) return;
      const on = S.on === true;
      const need = !on ? "" : S.running ? "" : " (parada)";
      const bgNote = on && !S.background
        ? `<div class="ds" style="margin-top:8px">Só observo enquanto o WebDark está aberto. Para observar sempre, ligue “Fechar na bandeja” acima: ele continua rodando perto do relógio.</div>` : "";
      const info = on
        ? `<div class="ds" style="margin-top:8px">Observando há <b>${days(S.observed_days)}</b> (${S.active_days} com uso)${need}. Histórico guardado: ${S.size_kb} KB neste PC.</div>` : "";
      const top = openTop && S.top.length
        ? `<div class="warn"><p><b class="h">O que está guardado (uma semana)</b>${S.top.map((t) => `${esc(t.name)}: ${t.fg_min} min em foco, ${t.ram_mb} MB de RAM em média`).join("\n")}</p>
           <p>Só isso: nome do programa e números. Nunca guardo título de janela, texto, arquivo nem endereço de site.</p></div>` : "";
      const never = S.never.length
        ? `<div class="tw-row"><div><div class="nm">Nunca sugerir</div><div class="ds">Programas que você mandou o WebDark deixar em paz.</div>
             <div class="apps" style="margin-top:8px">${S.never.map((x) => `<span>${esc(x)} <button class="more" data-un="${esc(x)}">tirar</button></span>`).join("")}</div></div></div>` : "";
      box.innerHTML = `<div class="tw-lab"><b>Recomendações</b><div class="sum">O WebDark aprende como você usa o PC e sugere o que dá pra melhorar.</div></div>
        <div class="panel tw-list">
          <div class="tw-row"><div><div class="nm">Observar como eu uso o PC</div>
            <div class="ds">Vê quanto tempo você usa cada programa e quanta memória e processador ele gasta, principalmente quando você joga. Com isso sugere fechar programas pesados ou tirar da inicialização o que você quase não usa.
              Fica tudo neste PC, nada é enviado. Dá pra desligar e apagar quando quiser.</div>${info}${bgNote}</div>
            <div class="sw ${on ? "on" : ""}" id="rc-sw" role="switch" tabindex="0" aria-checked="${on}" aria-label="Observar como eu uso o PC"></div></div>
          ${on ? `<div class="tw-row"><div><div class="nm">Quando recomendar</div>
              <div class="ds">Espero <input type="number" id="rc-days" min="3" max="30" value="${S.cfg.min_days}" style="width:64px"> dias de observação antes de sugerir tirar algo da inicialização.
              Conto como “pouco uso” menos de <input type="number" id="rc-min" min="1" max="120" value="${S.cfg.low_min_week}" style="width:64px"> minutos por semana na sua frente.</div>${top}</div>
              <div class="tools"><button class="ghost sm" id="rc-top">${openTop ? "Esconder" : "Ver o que guardei"}</button><button class="ghost sm" id="rc-clear">Apagar histórico</button></div></div>` : ""}
          ${never}
        </div>`;
      $("#rc-sw", box).onclick = toggle;
      if (on) {
        $("#rc-top", box).onclick = () => { openTop = !openTop; paint(); };
        $("#rc-clear", box).onclick = clear;
        $("#rc-days", box).onchange = $("#rc-min", box).onchange = saveCfg;
      }
      $$("[data-un]", box).forEach((b) => (b.onclick = async () => { await api.rec_act("heavy:" + b.dataset.un, "unnever"); S = await api.usage_state(); paint(); }));
    };
    const toggle = async () => {
      if (S.on !== true && !await rcConsent()) return;
      S = await api.usage_set(S.on !== true);
      toast(S.on ? "Observação ligada. As dicas aparecem depois de alguns dias de uso." : "Observação desligada.");
      paint();
    };
    const clear = async () => {
      if (!await confirmBox({ title: "Apagar o histórico de uso?", body: "Apago tudo que observei e as dicas que você já dispensou. A observação continua ligada e recomeça do zero.\nNão dá pra desfazer.", ok: "Apagar", danger: true })) return;
      S = await api.usage_clear();
      toast("Histórico apagado.");
      paint();
    };
    const saveCfg = async () => {
      S = await api.usage_cfg_set(+$("#rc-days", box).value || 7, +$("#rc-min", box).value || 10);
      paint();
    };
    S = await api.usage_state();
    paint();
  };
})();

// ================================================================ cartão no Início
(() => {
  const H = { S: null, alts: new Set(), how: new Set(), arm: null, undo: null, timer: null, armT: null, undoT: null, busy: false };
  const BADGE = { oficial: "Oficial", aberto: "Código aberto, de terceiros", terceiros: "De terceiros" };
  const mb = (n) => (n >= 1024 ? (n / 1024).toFixed(1).replace(".", ",") + " GB" : n + " MB");
  const days = (n) => `${n} ${n === 1 ? "dia" : "dias"}`;

  // também usado pela tela Memória (window.rcAltHtml), com o conjunto de "como funciona" abertos dela
  function altHtml(r, howSet = H.how) {
    return `<div class="rc-alts">${r.alts.map((a, i) => {
      const third = a.badge !== "oficial", key = r.id + "#" + i, how = howSet.has(key);
      return `<div class="rc-alt"><div class="rc-alt-h"><b>${esc(a.name)}</b><span class="rc-b ${esc(a.badge)}">${esc(BADGE[a.badge] || a.badge)}</span></div>
        <div class="rc-why">${esc(a.why)}</div>
        ${third ? `<div class="rc-warn">App de terceiros: não é feito por ${esc(r.name)}. O WebDark só abre o site oficial dele, nunca baixa nem instala nada.</div>` : ""}
        <div class="rc-alt-b"><button class="ghost sm" data-a="open" data-i="${i}">Abrir o site</button>
          <button class="more" data-a="how" data-i="${i}" aria-expanded="${how}">${how ? "Esconder" : "Como funciona no seu PC"}</button></div>
        ${how ? `<div class="rc-how">${esc(a.how)}<i>${esc(a.evidence)}</i></div>` : ""}</div>`;
    }).join("")}</div>`;
  }

  window.rcAltHtml = altHtml;

  function rowHtml(r) {
    const can = new Set(r.actions);
    const btns = [];
    if (can.has("close") && r.running) btns.push(`<button class="btn sm" data-a="close">${H.arm === r.id ? "Fechar mesmo?" : "Fechar"}</button>`);
    if (can.has("startup_off")) btns.push(`<button class="btn sm" data-a="startup_off">Tirar da inicialização</button>`);
    if (can.has("thermal")) btns.push(`<button class="btn sm" data-a="thermal">Ver a temperatura</button>`);
    if (r.alts.length) btns.push(`<button class="ghost sm" data-a="alt" aria-expanded="${H.alts.has(r.id)}">${H.alts.has(r.id) ? "Esconder alternativas" : r.alts.length > 1 ? "Ver alternativas" : "Ver alternativa"}</button>`);
    btns.push(`<button class="ghost sm" data-a="dismiss">Dispensar</button>`);
    if (r.kind !== "hot") btns.push(`<button class="link" data-a="never">Nunca sugerir</button>`);
    const ram = r.kind === "startup" || r.kind === "hot" ? "" : `<span class="rc-ram">~${mb(r.ram_mb)}</span>`;
    const tip = !r.alts.length && r.tip && r.kind !== "startup" ? `<div class="rc-tip">${esc(r.tip)}</div>` : "";
    return `<div class="rc-row" data-id="${esc(r.id)}"><div class="rc-main"><div class="rc-t"><b>${esc(r.title)}</b>${ram}</div>
      <div class="muted">${esc(r.text)}</div>${tip}</div><div class="rc-act">${btns.join("")}</div>${H.alts.has(r.id) && r.alts.length ? altHtml(r) : ""}</div>`;
  }

  // a dica do dock (beta): não vem do uso do PC, aparece enquanto ele não está instalado
  function dockHtml(S) {
    if (!S.dock) return "";
    const adopt = S.dock.mode === "adopt";
    const title = adopt ? "Você já usa a dock: deixe o WebDark cuidar dela" : "Dock e barra do topo estilo macOS";
    const text = adopt
      ? "O WebDark achou um ArcDockWin neste PC. Ele pode trocar pelo que vem junto, com os seus ajustes e apps fixados, e passar a ligar, desligar e mudar as opções na tela Dock. Ainda é beta."
      : "O ArcDockWin vem dentro do WebDark: uma dock com animações fluidas ao abrir e minimizar janelas e uma barra no alto com relógio, CPU e RAM. Ainda está em teste e só liga se você pedir.";
    return `<div class="rc-row" data-dock="1"><div class="rc-main"><div class="rc-t"><b>${title}</b><span class="tag q">Beta</span></div>
      <div class="muted">${text}</div></div>
      <div class="rc-act"><button class="btn sm" data-a="dock_go">${adopt ? "Ver" : "Conhecer"}</button><button class="ghost sm" data-a="dock_dismiss">Dispensar</button>
      <button class="link" data-a="dock_never">Nunca sugerir</button></div></div>`;
  }

  function paint() {
    const body = $("#rc-body"), meta = $("#rc-meta");
    if (!body) return;
    const S = H.S;
    if (!S) { body.innerHTML = '<div class="rc-empty"><span>Lendo…</span></div>'; meta.textContent = ""; return; }
    if (S.on !== true) {
      meta.textContent = "";
      body.innerHTML = dockHtml(S) + `<div class="rc-empty"><span>Ligue a observação e o WebDark aprende como você usa o PC: sugere fechar o que pesa enquanto você joga e tirar da inicialização o que você quase não usa. Fica tudo neste PC.</span>
        <button class="btn sm" data-a="enable">Ligar a observação</button></div>`;
      return;
    }
    meta.textContent = S.ready ? `Observando há ${days(Math.floor(S.observed_days))}` : "Aprendendo";
    const undo = H.undo ? `<div class="rc-undo"><span>${esc(H.undo.msg)}</span><button class="link" data-a="undo">Desfazer</button></div>` : "";
    const learn = !S.ready ? `<div class="rc-empty"><span>Ainda estou aprendendo como você usa o PC. Para sugerir o que tirar da inicialização, faltam ${days(Math.max(1, S.days_left))} de observação.</span></div>` : "";
    if (!S.recs.length) {
      body.innerHTML = undo + dockHtml(S) + (S.ready ? '<div class="rc-empty"><span>Nada para melhorar agora. O WebDark continua de olho.</span></div>' : learn);
      return;
    }
    body.innerHTML = undo + dockHtml(S) + S.recs.map(rowHtml).join("") + (S.ready ? "" : learn);
  }

  async function refresh() {
    if (H.busy || document.hidden || !$("#rc-body")) return;
    H.busy = true;
    try {
      const s = await api.rec_state();
      if (!$("#rc-body")) return;
      H.S = s;
      // a dica já está na tela do Início: não precisa avisar de novo no canto
      if (s.notify) api.rec_act(s.notify.id, "seen");
      paint();
    } catch (e) { /* a próxima volta tenta de novo */ }
    finally { H.busy = false; }
  }

  async function onClick(e) {
    const b = e.target.closest("[data-a]");
    if (!b) return;
    const a = b.dataset.a;
    if (a === "enable") {
      if (!await rcConsent()) return;
      await api.usage_set(true);
      toast("Observação ligada. As dicas aparecem depois de alguns dias de uso.");
      return refresh();
    }
    if (a === "undo") {
      const u = H.undo; H.undo = null;
      if (u) { const r = await api.rec_act(u.id, "startup_on"); toast(r.msg || "Pronto."); }
      return refresh();
    }
    if (a === "dock_go") return go("dock");
    if (a === "dock_dismiss" || a === "dock_never") {
      await api.rec_act("dock:arcdock", a === "dock_dismiss" ? "dismiss" : "never");
      toast(a === "dock_dismiss" ? "Dica escondida por 14 dias." : "A dica da dock não aparece mais. Dá para voltar em Configurações.");
      return refresh();
    }
    const row = b.closest(".rc-row"), id = row && row.dataset.id, r = id && H.S && H.S.recs.find((x) => x.id === id);
    if (!r) return;
    if (a === "alt") { H.alts.has(id) ? H.alts.delete(id) : H.alts.add(id); return paint(); }
    if (a === "thermal") return go("protect", "security");
    if (a === "how") { const k = id + "#" + b.dataset.i; H.how.has(k) ? H.how.delete(k) : H.how.add(k); return paint(); }
    if (a === "open") { if (!await api.rec_open_alt(r.exe, +b.dataset.i)) toast("Não consegui abrir o site."); return; }
    if (a === "close") {
      if (H.arm !== id) {                       // 1º clique pede confirmação ali mesmo; o 2º fecha
        H.arm = id; clearTimeout(H.armT); H.armT = setTimeout(() => { H.arm = null; paint(); }, 5000);
        return paint();
      }
      H.arm = null; clearTimeout(H.armT);
    }
    busy(1);
    try {
      const res = await api.rec_act(id, a);
      if (a === "dismiss") toast("Dica escondida por 14 dias.");
      else if (a === "never") toast(`${r.name} fica de fora das dicas. Dá para voltar em Configurações.`);
      else if (!res.ok) toast(res.msg || "Não consegui.");
      else if (a === "startup_off") { H.undo = { id, msg: res.msg }; clearTimeout(H.undoT); H.undoT = setTimeout(() => { H.undo = null; paint(); }, 25000); }
      else toast(res.msg);
    } finally { busy(-1); }
    refresh();
  }

  const origMount = Pages.home.mount, origUnmount = Pages.home.unmount;
  Pages.home.mount = function (el, tab) {
    origMount.call(this, el, tab);
    const live = $(".live4", el);
    if (!live) return;
    const sec = document.createElement("section");
    sec.className = "panel rc";
    sec.id = "rc-home";
    sec.innerHTML = '<div class="ph"><b>Recomendações</b><span class="meta" id="rc-meta"></span></div><div id="rc-body"></div>';
    live.parentNode.insertBefore(sec, live);
    sec.onclick = onClick;
    paint();
    if (H.first) H.first();
    H.first = later(refresh, SETTLE + 1800);               // lê processos e inicialização depois do resto da abertura (core.js: SETTLE, later)
    clearInterval(H.timer);
    H.timer = setInterval(refresh, 60000);
  };
  Pages.home.unmount = function () {
    clearInterval(H.timer); if (H.first) { H.first(); H.first = null; }
    return origUnmount ? origUnmount.apply(this, arguments) : undefined;
  };
})();

// ================================================================ aviso pequeno no canto
// Uma dica nova e relevante por dia, só com a janela à vista e fora do Início (lá o cartão já mostra).
(() => {
  let hideT = null;
  const pop = () => {
    let p = $("#rc-pop");
    if (!p) { p = document.createElement("div"); p.id = "rc-pop"; p.setAttribute("role", "status"); document.body.appendChild(p); }
    return p;
  };
  const hide = () => { clearTimeout(hideT); const p = $("#rc-pop"); if (p) p.classList.remove("on"); };
  function show(n) {
    const p = pop();
    const mbTxt = n.ram_mb >= 1024 ? (n.ram_mb / 1024).toFixed(1).replace(".", ",") + " GB" : n.ram_mb + " MB";
    p.innerHTML = `<div class="rc-pk">Dica do WebDark</div><b>${esc(n.title)}</b>
      <div class="muted">Dá para liberar cerca de <strong>${mbTxt}</strong>.</div>
      <div class="rc-pb"><button class="btn sm" data-p="go">Ver a dica</button><button class="ghost sm" data-p="x">Agora não</button></div>
      <button class="rc-px" data-p="x" aria-label="Fechar">${ICON("close")}</button>`;
    p.onclick = (e) => { const k = e.target.closest("[data-p]"); if (!k) return; hide(); if (k.dataset.p === "go") go("home"); };
    if (!p.classList.contains("on")) { void p.offsetWidth; p.classList.add("on"); }   // lê o estilo fechado antes: sem isso o aviso novo aparecia de uma vez, sem deslizar
    clearTimeout(hideT);
    hideT = setTimeout(hide, 25000);
    api.rec_act(n.id, "seen");                 // conta como avisada: no máximo 1 aviso por dia
  }
  async function poll() {
    const modal = $("#modal");
    if (document.visibilityState !== "visible" || current === "home" || (modal && !modal.hidden)) return;
    try {
      const s = await api.rec_state();
      if (s && s.on === true && s.notify && current !== "home") show(s.notify);
    } catch (e) { /* tenta de novo na próxima */ }
  }
  window.rcPollNow = poll;                      // para testar sem esperar os 90 s
  setTimeout(poll, 90 * 1000);
  setInterval(poll, 15 * 60 * 1000);
})();
