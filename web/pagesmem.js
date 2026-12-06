// Tela Memória (aba de Velocidade): RAM agora, quanto pesam os programas em segundo plano (o congelar e o aliviar
// ficam no Modo game), arquivo de paginação e o desfazer do que versões antigas mudavam (SvcHost e serviços).
Pages.memuse = (() => {
  const S = { ram: null, groups: [], deep: null, loading: false, timer: null };
  const alive = () => current === "mem";
  const isAdmin = () => !!(window.INFO && window.INFO.admin);
  const ok = (r) => { if (r && r.ok === false) { toast("" + r.msg); return false; } return true; };
  const adminTag = () => (isAdmin() ? "" : ' <span class="tag q">Precisa de admin</span>');
  const card = (id, title, sub, body = "") => `<h2>${title}${sub ? ` <span class="muted" style="font-weight:400">${sub}</span>` : ""}</h2><div class="card" id="${id}" style="padding:14px 18px">${body}</div>`;
  const mins = (s) => Math.max(1, Math.ceil(s / 60)) + " min";
  const act = async (fn) => { busy(1); try { return await fn(); } finally { busy(-1); } };

  // --------------------------------------------------------------------- RAM agora
  function paintRam() {
    const box = $("#m-ram");
    if (!box) return;
    const r = S.ram;
    if (!r) { box.innerHTML = '<div class="muted">Lendo a memória…</div>'; return; }
    const col = r.percent >= 90 ? "#ef6b78" : r.percent >= 75 ? "#e5a93b" : "#c6f24e";
    box.innerHTML = `<b>${fmt(r.total - r.avail)} em uso de ${fmt(r.total)}</b> <span class="muted">• ${fmt(r.avail)} disponíveis • ${r.percent}%</span>
      <div class="meter" style="margin:8px 0"><i style="width:${r.percent}%;background:${col}"></i></div>
      <div class="muted">Pouca RAM disponível o tempo todo? Feche abas e programas, ou deixe o Modo game tirar da RAM o que fica aberto enquanto você joga (abaixo). “Limpar a RAM” não deixa o PC mais rápido: o Windows já usa a memória livre como cache e devolve na hora quando um programa precisa.</div>`;
  }

  // ------------------------------------------------------------- programas em segundo plano
  // Congelar e aliviar o que fica aberto enquanto você joga mudou para a tela Modo game (pagesgamemode.js).
  // Aqui fica só quanto cada um pesa agora e o atalho para lá.
  function paintApps() {
    const box = $("#m-apps");
    if (!box) return;
    const g = (S.groups || []).slice().sort((a, b) => b.rss - a.rss);
    const frozen = g.filter((x) => x.frozen);
    const chips = g.map((x) => x.frozen
      ? `<span class="care">${esc(x.label)} congelado, volta em ${mins(x.frozen.left)}</span>`
      : `<span>${esc(x.label)} <b>${fmt(x.rss)}</b></span>`).join("");
    box.innerHTML = `<div class="t"><b>Isso agora fica no Modo game</b>
        <div class="muted">Discord, Spotify e navegadores guardam muita RAM mesmo parados. Enquanto você joga, o Modo game tira da RAM o que não está na sua tela e mantém o que você usa (a chamada, a música). Tudo volta quando o jogo fecha. Congelar um app na mão também fica lá.</div>
        ${g.length ? `<div class="apps">${chips}</div>` : '<div class="muted" style="margin-top:8px">Nenhum desses apps está aberto agora.</div>'}</div>
      <button class="btn" id="m-gm">${frozen.length ? "Ver no Modo game" : "Abrir o Modo game"}</button>`;
    $("#m-gm").onclick = () => go("gamemode");
  }

  async function refreshGroups() {
    try {
      const d = await api.mem_groups();
      if (!alive()) return;
      S.ram = d.ram; S.groups = d.groups || []; paintRam(); paintApps();
    } catch (e) { console.error(e); }
  }

  // ------------------------------------------------------------------ arquivo de paginação
  function paintPf() {
    const box = $("#m-pf");
    if (!box) return;
    const d = S.deep && S.deep.pagefile;
    if (!d) { box.innerHTML = '<div class="muted">Lendo o arquivo de paginação…</div>'; return; }
    const use = d.use[0], cur = d.set[0];
    box.innerHTML = `<div class="muted">É um “pedaço de disco” que o Windows usa como RAM extra. Seu PC tem ${d.ram_gb} GB de RAM.</div>
      <div style="margin-top:8px"><b>Agora:</b> ${d.auto ? "o Windows escolhe sozinho" : cur ? `fixo em ${cur.InitialSize} a ${cur.MaximumSize} MB` : "sem arquivo definido"}${use ? ` <span class="muted">• em uso ${use.CurrentUsage} MB, pico ${use.PeakUsage} MB</span>` : ""}</div>
      ${d.auto ? "" : `<div class="tools" style="margin-top:10px"><button class="btn" id="m-pfauto">Deixar o Windows escolher${adminTag()}</button></div>`}
      <div class="muted" style="margin-top:6px">${d.auto ? "Está no automático, que é o melhor na maioria dos PCs." : "Tamanho fixo raramente ajuda e, se ficar pequeno, jogos e programas podem fechar sozinhos. Recomendo voltar ao automático (precisa reiniciar)."} Não desligue o arquivo de paginação.</div>`;
    const pa = $("#m-pfauto");
    if (pa) pa.onclick = async () => { const r = await act(() => api.mem_pagefile_auto()); if (ok(r)) { toast("" + r.msg); api.mem_deep(); } };
  }

  // ------------------------------------------------- desfazer o que versões antigas mudavam
  // SvcHost e "serviços que dá pra desligar" saíram do app (não davam desempenho). Quem usou volta ao padrão aqui.
  function paintLegacy() {
    const box = $("#m-legacy"), lg = S.deep && S.deep.legacy;
    if (!box) return;
    const items = !lg ? [] : [].concat(lg.svchost ? ["Agrupamento de serviços (SvcHost) fora do padrão"] : [],
      lg.services.map((s) => `Serviço desligado: ${esc(s.title)} (era ${esc(s.was)})`));
    box.hidden = !items.length;
    if (!items.length) return;
    box.innerHTML = `<h2>Desfazer ajustes antigos</h2><div class="card" style="padding:14px 18px">
      <div class="muted">Versões antigas do WebDark mudavam isto. Esses ajustes saíram porque não deixam o PC mais rápido e podem tirar recursos do Windows. Recomendo voltar ao padrão.</div>
      <ul class="muted" style="margin:8px 0 0 18px">${items.map((t) => `<li>${t}</li>`).join("")}</ul>
      <div class="tools" style="margin-top:10px"><button class="btn" id="m-undo">Voltar ao padrão${adminTag()}</button></div></div>`;
    $("#m-undo").onclick = async () => { const r = await act(() => api.mem_legacy_undo()); if (ok(r)) { toast("" + r.msg); api.mem_deep(); } };
  }

  on("mem:deep", (d) => { S.deep = d; paintPf(); paintLegacy(); });

  // ----------------------------------------------------------------------------- tela
  async function load() {
    if (S.loading) return;
    S.loading = true; busy(1);
    try {
      const d = await api.mem_scan();
      S.ram = d.ram; S.groups = d.groups || [];
    } finally { S.loading = false; busy(-1); }
    if (!alive()) return;
    for (const paint of [paintRam, paintApps]) {
      try { paint(); } catch (e) { console.error(paint.name, e); }
    }
    api.mem_deep();
  }

  return {
    mount(el) {
      el.innerHTML = head("Memória", "Veja o uso da RAM, o que pesa nela e o arquivo de paginação. Tudo dá pra desfazer.") + `<div class="scroll">
        ${card("m-ram", "Memória agora", "")}
        <h2>Programas em segundo plano</h2><div class="card gm-memcard" id="m-apps"></div>
        ${card("m-pf", "Arquivo de paginação", "")}
        <div id="m-legacy" hidden></div></div>`;
      paintRam(); paintApps(); paintPf(); paintLegacy();
    },
    show() {
      load();
      clearInterval(S.timer);
      S.timer = setInterval(() => { if (alive()) refreshGroups(); else { clearInterval(S.timer); S.timer = null; } }, 10000);   // RAM ao vivo
    },
    unmount() { clearInterval(S.timer); S.timer = null; },
  };
})();
