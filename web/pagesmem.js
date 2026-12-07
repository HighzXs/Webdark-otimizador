// Tela Memória (aba de Velocidade): RAM agora, quanto pesam os programas em segundo plano (o congelar e o aliviar
// ficam no Modo game), programas que dá para trocar por versões mais leves e o arquivo de paginação.
Pages.memuse = (() => {
  const S = { ram: null, groups: [], deep: null, loading: false, timer: null, alts: null, open: new Set(), how: new Set() };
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

  // ------------------------------------------------- trocar por versões mais leves (catálogo alternatives.json)
  // Mostra na hora o que está aberto, instalado ou no histórico de uso, sem esperar as recomendações do Início.
  function paintAlts() {
    const box = $("#m-alt");
    if (!box) return;
    const L = S.alts;
    if (!L) { box.innerHTML = '<div class="muted">Procurando programas que têm versão mais leve…</div>'; return; }
    if (!L.length) { box.innerHTML = '<div class="muted">Nenhum programa seu tem uma alternativa mais leve no catálogo do WebDark.</div>'; return; }
    box.innerHTML = `<div class="muted" style="margin-bottom:6px">Programas seus que têm opção que gasta menos RAM. O WebDark só abre o site oficial de cada uma, nunca baixa nem instala nada.</div>` +
      L.map((r) => {
        const open = S.open.has(r.id);
        const ram = r.running ? `<span class="rc-ram">~${fmt(r.ram_mb * 1048576)} agora</span>` : r.ram_mb ? `<span class="rc-ram">~${fmt(r.ram_mb * 1048576)} em média</span>` : `<span class="rc-ram">instalado</span>`;
        return `<div class="rc-row" data-id="${esc(r.id)}"><div class="rc-main"><div class="rc-t"><b>${esc(r.name)}</b>${ram}</div>
          ${r.note ? `<div class="rc-tip">${esc(r.note)}</div>` : ""}</div>
          <div class="rc-act"><button class="ghost sm" data-a="alt" aria-expanded="${open}">${open ? "Esconder" : r.alts.length > 1 ? `Ver ${r.alts.length} alternativas` : "Ver alternativa"}</button></div>
          ${open && window.rcAltHtml ? window.rcAltHtml(r, S.how) : ""}</div>`;
      }).join("");
  }

  async function onAlt(e) {
    const b = e.target.closest("[data-a]"), row = b && b.closest(".rc-row");
    if (!row) return;
    const id = row.dataset.id, r = (S.alts || []).find((x) => x.id === id);
    if (!r) return;
    const a = b.dataset.a;
    if (a === "alt") { S.open.has(id) ? S.open.delete(id) : S.open.add(id); return paintAlts(); }
    if (a === "how") { const k = id + "#" + b.dataset.i; S.how.has(k) ? S.how.delete(k) : S.how.add(k); return paintAlts(); }
    if (a === "open" && !await api.rec_open_alt(r.exe, +b.dataset.i)) toast("Não consegui abrir o site.");
  }

  async function loadAlts() {
    try { const l = await api.mem_alternatives(); if (alive()) { S.alts = l || []; paintAlts(); } } catch (e) { console.error(e); }
  }

  on("mem:deep", (d) => { S.deep = d; paintPf(); });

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
    loadAlts();
    api.mem_deep();
  }

  return {
    mount(el) {
      el.innerHTML = head("Memória", "Veja o uso da RAM, o que pesa nela e o arquivo de paginação. Tudo dá pra desfazer.") + `<div class="scroll">
        ${card("m-ram", "Memória agora", "")}
        <h2>Programas em segundo plano</h2><div class="card gm-memcard" id="m-apps"></div>
        ${card("m-alt", "Trocar por versões mais leves", "")}
        ${card("m-pf", "Arquivo de paginação", "")}</div>`;
      $("#m-alt").classList.add("rc");          // mesmo visual das dicas do Início (recs.css)
      $("#m-alt").onclick = onAlt;
      paintRam(); paintApps(); paintAlts(); paintPf();
    },
    show() {
      load();
      clearInterval(S.timer);
      S.timer = setInterval(() => { if (alive()) refreshGroups(); else { clearInterval(S.timer); S.timer = null; } }, 10000);   // RAM ao vivo
    },
    unmount() { clearInterval(S.timer); S.timer = null; },
  };
})();
