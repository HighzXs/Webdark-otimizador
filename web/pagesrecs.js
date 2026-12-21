// Recomendações: opt-in e histórico em Configurações, alternativas leves e aviso pequeno no canto (o Início mostra a fila).
// Backend: usage.py (observa) e recs.py (dicas); Api usage_*, rec_*.

// Aviso de privacidade antes de ligar a observação.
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

// ================================================================ alternativas leves (tela Memória)
(() => {
  const BADGE = { oficial: "Oficial", aberto: "Código aberto, de terceiros", terceiros: "De terceiros" };
  function altHtml(r, howSet) {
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
})();

// ================================================================ aviso pequeno no canto
// Uma dica nova e relevante por dia, só com a janela à vista e fora do Início (lá a fila já mostra).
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
