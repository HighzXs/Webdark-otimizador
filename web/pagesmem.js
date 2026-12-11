// Tela Memória (aba de Velocidade): RAM por dentro (PDH), quem mais usa, histórico de apertos e vazamentos (memwatch.py),
// quanto pesam os programas em segundo plano (o congelar e o aliviar
// ficam no Modo game), programas que dá para trocar por versões mais leves, o arquivo de paginação e a compressão de memória.
Pages.memuse = (() => {
  const S = { ram: null, detail: null, top: null, hist: null, groups: [], deep: null, loading: false, timer: null, alts: null, open: new Set(), how: new Set() };
  const alive = () => current === "mem";
  const isAdmin = () => !!(window.INFO && window.INFO.admin);
  const ok = (r) => { if (r && r.ok === false) { toast("" + r.msg); return false; } return true; };
  const adminTag = () => (isAdmin() ? "" : ' <span class="tag q">Precisa de admin</span>');
  const card = (id, title, sub, body = "") => `<h2>${title}${sub ? ` <span class="muted" style="font-weight:400">${sub}</span>` : ""}</h2><div class="card" id="${id}" style="padding:14px 18px">${body}</div>`;
  const mins = (s) => Math.max(1, Math.ceil(s / 60)) + " min";
  const act = async (fn) => { busy(1); try { return await fn(); } finally { busy(-1); } };

  // --------------------------------------------------------------------- RAM agora
  // Barra por dentro (em uso, comprimida, cache, livre) e o estado: tem folga, está apertada ou faltando.
  const LV = {
    ok: ["var(--ok)", "Folga boa. O que aparece como cache é usado pelo Windows para abrir as coisas mais rápido e volta na hora quando um programa precisa."],
    alta: ["var(--care)", "A RAM está apertada. Se for durante um jogo, feche o navegador ou o que estiver pesando (lista abaixo) antes de jogar."],
    critica: ["var(--danger)", "A RAM está acabando. O Windows está usando o disco no lugar dela e tudo fica lento. Feche algum programa grande agora."],
  };

  function paintRam() {
    const box = $("#m-ram");
    if (!box) return;
    const r = S.ram, d = S.detail;
    if (!r) { box.innerHTML = `<div class="muted">${S.err ? "Não consegui ler a memória agora. Tento de novo em alguns segundos." : "Lendo a memória…"}</div>`; return; }
    if (!d || !d.pdh) {                     // sem os contadores do Windows: só o uso, como antes
      const col = r.percent >= 90 ? "var(--danger)" : r.percent >= 75 ? "var(--care)" : "var(--ok)";
      box.innerHTML = `<b>${fmt(r.total - r.avail)} em uso de ${fmt(r.total)}</b> <span class="muted">• ${fmt(r.avail)} disponíveis • ${Math.round(r.percent)}%</span>
        <div class="meter" style="margin:8px 0"><i style="width:${r.percent}%;background:${col}"></i></div>`;
      return;
    }
    const T = d.total, pct = (v) => Math.max(0, Math.min(100, (v || 0) * 100 / T));
    const comp = d.compressed || 0, standby = d.standby || 0, free = d.free || 0;
    const used = Math.max(0, d.used - comp);
    const [col, msg] = LV[d.level] || LV.ok;
    const seg = [["Em uso", used, col], ["Comprimida", comp, "#9cc3ff"], ["Cache", standby, "color-mix(in oklab, var(--accent) 45%, #3a3d44)"], ["Livre", free, "var(--raised)"]]
      .filter((x) => x[1] > 0);
    const commit = d.commit && d.commit_limit
      ? `<div><b>${fmt(d.commit)} de ${fmt(d.commit_limit)}</b> confirmados <span class="muted">(${Math.round(d.commit_pct)}%)</span>
          <div class="muted">O quanto os programas pediram, somando a RAM e o arquivo de paginação. Perto de 100%, programas fecham com “sem memória”.</div></div>` : "";
    const faults = d.hard_faults >= 300
      ? `<div><b>${d.hard_faults} leituras/s</b> do disco por falta de RAM<div class="muted">Valores altos por muito tempo causam engasgos. Um pico ao abrir um programa é normal.</div></div>`
      : `<div><b>Quase nenhuma leitura</b> do disco por falta de RAM<div class="muted">Bom sinal: o que os programas usam está na memória.</div></div>`;
    box.innerHTML = `<b>${fmt(d.used)} em uso de ${fmt(T)}</b> <span class="muted">• ${fmt(d.avail)} disponíveis • ${Math.round(d.percent)}%</span>
      <div class="mb-bar" role="img" aria-label="Divisão da memória">${seg.map(([n, v, c]) => `<i title="${n}: ${fmt(v)}" style="width:${pct(v)}%;background:${c}"></i>`).join("")}</div>
      <div class="mb-leg">${seg.map(([n, v, c]) => `<span style="--c:${c}">${n} <b>${fmt(v)}</b></span>`).join("")}</div>
      <div class="mb-stat" style="--c:${col}">${msg}</div>
      <div class="mb-grid">${commit}${faults}</div>
      <div class="muted" style="margin-top:10px">Cache não é RAM perdida: o Windows devolve na hora quando um programa precisa. Liberar memória (abaixo) só vale quando a RAM livre de verdade acaba.</div>`;
  }

  // ------------------------------------------------------- liberar memória (como o menu Empty do RAMMap)
  const FREE_BTN = [["leve", "Liberar (leve)", "Grava a lista modificada e solta só o cache de baixa prioridade. Não atrapalha nada."],
    ["jogo", "Liberar para jogar", "Grava a lista modificada e esvazia todo o cache. Use antes de abrir um jogo pesado, se ele engasga."],
    ["tudo", "Liberar tudo (RAMMap)", "Tudo do menu Empty do RAMMap, inclusive a memória dos programas. Libera mais, mas os programas abertos voltam a carregar do disco."]];

  function paintFree() {
    const box = $("#m-free");
    if (!box) return;
    const O = S.freeOpt;
    if (!O) { box.innerHTML = `<div class="muted">${S.freeErr ? "Não consegui ler as opções agora. Abra esta tela de novo para tentar." : "Carregando…"}</div>`; return; }
    const A = O.auto || {}, res = S.freeRes;
    const pick = S.pick || (S.pick = new Set(O.presets.leve));
    const stepTxt = (x) => `<span class="${x.ok ? "" : "muted"}">${esc(x.name)}${x.ok ? ` <b>+${fmt(x.freed)}</b>` : " (não deu)"}</span>`;
    box.innerHTML = `<div class="muted">Faz o mesmo que o menu Empty do RAMMap. Nada se perde: o Windows só joga fora cópias que guardava de cache, ou manda para o disco o que já estava pronto para ir.
        <b style="color:var(--soft)">Ajuda</b> quando um jogo engasga e a RAM livre está perto de zero, ou logo depois de fechar um programa pesado.
        <b style="color:var(--soft)">Não ajuda</b> com o PC parado nem aumenta FPS: o número “disponível” sobe, mas o que você abrir em seguida carrega do disco de novo.</div>
      <div class="mf-btns">${FREE_BTN.map(([k, t, d]) => `<button class="${k === "leve" ? "btn" : "ghost"}" data-free="${k}" title="${esc(d)}"${S.freeing ? " disabled" : ""}>${t}</button>`).join("")}
        <button class="ghost sm" id="mf-more" aria-expanded="${!!S.freeMore}">${S.freeMore ? "Esconder etapas" : "Escolher etapas"}</button></div>
      ${O.admin ? "" : `<div class="muted" style="margin-top:6px">Precisa do WebDark aberto como administrador.${adminTag()}</div>`}
      ${S.freeing ? '<div class="mb-stat" style="--c:var(--accent)">Liberando memória… pode levar alguns segundos.</div>' : ""}
      ${res ? (res.ok ? `<div class="mb-stat" style="--c:var(--ok)"><div><b>${esc(res.msg)}</b><div class="mf-steps">${(res.steps || []).map(stepTxt).join("")}</div></div></div>`
        : `<div class="mb-stat" style="--c:var(--danger)">${esc(res.msg || "Falhou.")}</div>`) : ""}
      ${S.freeMore ? `<div class="mf-list">${O.actions.map((a) => `<label class="mf-act" data-id="${a.id}"><div class="cb ${pick.has(a.id) ? "on" : ""}"></div>
          <div><b>${esc(a.name)}</b><div class="muted">${esc(a.desc)}</div></div></label>`).join("")}
        <div class="tools" style="margin-top:8px"><button class="btn sm" id="mf-run"${S.freeing || !pick.size ? " disabled" : ""}>Liberar o que marquei</button></div></div>` : ""}
      <div class="mf-auto"><div class="sw ${A.on ? "on" : ""}" id="mf-sw" role="switch" aria-checked="${!!A.on}"></div>
        <div><b>Liberar sozinho durante jogos quando a RAM livre cair abaixo de
          <select id="mf-lim">${[512, 1024, 2048].map((v) => `<option value="${v}"${(A.free_mb || 1024) === v ? " selected" : ""}>${v >= 1024 ? v / 1024 + " GB" : v + " MB"}</option>`).join("")}</select></b>
          <div class="muted">Como o ISLC: só esvazia o cache quando a RAM livre de verdade acaba e o cache passa de 1 GB, no máximo a cada 5 min. Nunca mexe na memória dos programas.${S.hist && S.hist.auto && S.hist.auto.count ? ` Liberou sozinho ${S.hist.auto.count}× (${fmt(S.hist.auto.freed)}) desde que o WebDark abriu.` : ""}</div></div></div>`;
    $$("[data-free]", box).forEach((b) => { b.onclick = () => runFree(O.presets[b.dataset.free], b.dataset.free === "tudo"); });
    $("#mf-more").onclick = () => { S.freeMore = !S.freeMore; paintFree(); };
    $$(".mf-act", box).forEach((l) => {
      l.onclick = (e) => { e.preventDefault(); const id = l.dataset.id; if (pick.has(id)) pick.delete(id); else pick.add(id); paintFree(); };
    });
    const run = $("#mf-run");
    if (run) run.onclick = () => runFree([...pick], pick.has("working_sets"));
    const saveAuto = async (on) => {
      const lim = +$("#mf-lim").value;
      const r = await api.mem_free_auto_set(on, lim, true);
      if (ok(r)) { O.auto = { ...A, on, free_mb: lim }; toast("" + r.msg); }
      paintFree();
    };
    $("#mf-sw").onclick = () => saveAuto(!A.on);
    $("#mf-lim").onchange = () => { if (A.on) saveAuto(true); else A.free_mb = +$("#mf-lim").value; };
  }

  async function runFree(actions, heavy) {
    if (S.freeing) return;
    if (heavy && !await confirmBox({ title: "Esvaziar a memória dos programas?", body: "Libera bastante na hora, mas tudo que está aberto (navegador, Discord, o próprio jogo) volta a carregar do disco quando você usar. Pode engasgar por alguns segundos. Nada é perdido.", ok: "Liberar" })) return;
    const r = await api.mem_free(actions);
    if (!ok(r)) return;
    S.freeing = true; S.freeRes = null; paintFree();
    clearTimeout(S.freeT);                       // sem resposta em 1 min (erro no Python): destrava os botões
    S.freeT = setTimeout(() => {
      if (!S.freeing) return;
      S.freeing = false; S.freeRes = { ok: false, msg: "O Windows não respondeu. Tente de novo." };
      if (alive()) paintFree();
    }, 60000);
  }

  on("mem:freed", (r) => {
    clearTimeout(S.freeT);
    S.freeing = false; S.freeRes = r || { ok: false, msg: "Falhou." };
    if (!alive()) return;
    paintFree(); refreshGroups();
  });

  async function loadFree() {
    let o = null;
    try { o = await api.mem_free_options(); } catch (e) { console.error(e); }
    if (!alive()) return;
    if (o && o.presets && o.actions) S.freeOpt = o;
    S.freeErr = !S.freeOpt;
    paintFree();
  }

  // ------------------------------------------------------------------- quem mais usa agora
  function paintTop() {
    const box = $("#m-top");
    if (!box) return;
    const L = S.top;
    if (!L) { box.innerHTML = `<div class="muted">${S.err ? "Não consegui ler os programas agora." : "Somando a memória de cada programa…"}</div>`; return; }
    if (!L.length) { box.innerHTML = '<div class="muted">Não consegui ler os programas agora.</div>'; return; }
    const max = Math.max(...L.map((x) => x.rss), 1);
    box.innerHTML = L.map((x) => `<div class="mt-row"><div class="mt-name"><b title="${esc(x.name)}">${esc(x.name)}</b>${x.count > 1 ? `<span class="muted">×${x.count}</span>` : ""}${x.windows ? ' <span class="tag keep">Windows</span>' : ""}</div>
        <div class="meter"><i style="width:${(x.rss * 100 / max).toFixed(1)}%"></i></div><div class="n">${fmt(x.rss)}</div></div>`).join("") +
      `<div class="tools" style="margin-top:10px"><button class="ghost sm" id="m-proc">Fechar algum em Processos</button></div>`;
    $("#m-proc").onclick = () => go("protect", "proc");
  }

  // ---------------------------------------------------------- histórico de apertos e vazamentos
  const when = (t) => new Date(t * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  const dur = (a, b) => { const m = Math.max(1, Math.round(((b || Date.now() / 1000) - a) / 60)); return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : `${m} min`; };

  function evHtml(e, live) {
    const who = (e.top || []).slice(0, 3).map((x) => `${esc(x.name)} ${fmt(x.rss)}`).join(", ");
    const lv = e.level === "critica" ? "Faltou RAM" : "RAM apertada";
    return `<div class="mh-ev"><b>${live ? "Agora: " : ""}${lv}${e.game ? ` jogando ${esc(e.game)}` : ""}</b>
      <span class="when">• ${when(e.start)} • ${live ? "há" : "por"} ${dur(e.start, e.end)}</span>
      <div class="muted">Sobrou só ${fmt(e.min_avail)} livre (${Math.round(e.min_avail_pct)}%)${e.max_commit_pct >= 90 ? `, memória confirmada em ${Math.round(e.max_commit_pct)}%` : ""}.</div>
      ${who ? `<div class="who">Quem mais usava: ${who}</div>` : ""}</div>`;
  }

  function paintHist() {
    const box = $("#m-hist");
    if (!box) return;
    const H = S.hist;
    if (!H) { box.innerHTML = `<div class="muted">${S.histErr ? "Não consegui ler o histórico agora." : "Lendo o histórico…"}</div>`; return; }
    const ev = H.events || [], leaks = H.leaks || [];
    const games = ev.filter((e) => e.game).length;
    let html = "";
    if (!ev.length && !H.now) {
      html = `<div class="muted">Nenhum aperto de memória nos últimos 14 dias. O WebDark confere a RAM a cada 15 s enquanto está aberto (também na bandeja), sem pesar nada, e anota aqui quando ela aperta, com o jogo e quem mais usava.</div>`;
    } else {
      html = `<div class="muted" style="margin-bottom:4px">${ev.length ? `${ev.length} ${ev.length === 1 ? "aperto" : "apertos"} nos últimos 14 dias${games ? `, ${games} durante jogos` : ""}.` : ""}
        ${games ? " Se acontece sempre no mesmo jogo, feche o navegador antes de jogar ou deixe o Modo game ligado. Se acontece mesmo assim, o jogo pede mais RAM do que o PC tem." : ""}</div>` +
        (H.now ? evHtml(H.now, true) : "") + ev.slice(0, 6).map((e) => evHtml(e, false)).join("");
    }
    html += `<div class="mh-sub">Crescendo sem parar</div>`;
    html += leaks.length
      ? leaks.map((l) => `<div class="mh-ev"><b>${esc(l.name)}</b> <span class="when">• de ${fmt(l.from)} para ${fmt(l.to)} em ${l.minutes} min (+${fmt(l.per_hour)}/h)</span>
          <div class="muted">A memória desse programa só sobe. Se você não abriu nada novo nele (abas, mapas, vídeos), pode ser um vazamento: fechar e abrir de novo devolve a RAM.</div></div>`).join("")
      : `<div class="muted">${H.tracked_minutes >= 30 ? "Nenhum programa crescendo sem parar." : `Precisa de pelo menos 30 min de observação (agora: ${H.tracked_minutes} min).`}</div>`;
    if (ev.length) html += `<div class="tools" style="margin-top:10px"><button class="ghost sm" id="m-hclear">Apagar histórico</button></div>`;
    box.innerHTML = html;
    const c = $("#m-hclear");
    if (c) c.onclick = async () => {
      if (!await confirmBox({ title: "Apagar o histórico de apertos?", body: "Some a lista dos últimos 14 dias. O WebDark continua anotando os próximos.", ok: "Apagar" })) return;
      const r = await act(() => api.mem_history_clear());
      if (ok(r)) { toast((r && r.msg) || "Histórico apagado."); loadHist(); }
    };
  }

  async function loadHist() {
    let h = null;
    try { h = await api.mem_history(); } catch (e) { console.error(e); }
    if (!alive()) return;
    if (h) S.hist = h;                                   // leitura que falhou mantém a anterior
    S.histErr = !h;
    paintHist(); if (S.freeOpt) paintFree();
  }

  // ---------------------------------------------------------------- compressão de memória
  function paintMma() {
    const box = $("#m-mma");
    if (!box) return;
    const D = S.deep;
    if (!D) { box.innerHTML = '<div class="muted">Lendo…</div>'; return; }
    const intro = `<div class="muted">Quando a RAM aperta, o Windows comprime o que está parado em vez de mandar para o disco. Comprimir é bem mais rápido que ler do disco, então isso ajuda, principalmente com 8 ou 16 GB. Vem ligado de fábrica.</div>`;
    const m = D.mmagent;
    if (!m) {
      box.innerHTML = intro + `<div style="margin-top:8px">${D.admin ? "Não consegui ler o estado agora." : `Para ver se está ligada, abra o WebDark como administrador.${adminTag()}`}</div>`;
      return;
    }
    const line = (k, name, on, tip) => `<div style="margin-top:10px"><b>${name}:</b> ${on ? "ligada" : "desligada"}
      ${on ? "" : `<button class="ghost sm" data-mma="${k}" style="margin-left:8px">Ligar de novo</button>`}<div class="muted">${tip}</div></div>`;
    box.innerHTML = intro +
      line("compression", "Compressão de memória", m.compression, m.compression ? "Está como o Windows recomenda. Desligar não dá FPS e faz o PC usar mais o disco quando a RAM aperta." : "Algum otimizador ou tutorial desligou. Recomendo ligar de novo (precisa reiniciar).") +
      line("combining", "Combinação de páginas", m.combining, m.combining ? "Junta páginas iguais de programas diferentes numa só. Gasta quase nada." : "Desligada. Não faz mal, mas também não ajudava em nada estar desligada.");
    $$("[data-mma]", box).forEach((b) => { b.onclick = async () => { const r = await act(() => api.mem_mmagent_enable(b.dataset.mma)); if (ok(r)) { toast("" + r.msg); api.mem_deep(); } }; });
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

  // guarda uma leitura de mem_scan/mem_groups; resposta vazia ou quebrada mantém a anterior na tela
  function take(d) {
    if (!d || !d.ram) { S.err = !S.ram; return false; }
    S.ram = d.ram; S.detail = d.detail || null; S.top = d.top || []; S.groups = d.groups || []; S.err = false;
    return true;
  }

  async function refreshGroups() {
    try {
      const d = await api.mem_groups();
      if (!alive()) return;
      if (take(d)) { paintRam(); paintTop(); paintApps(); }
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
    if (!L) { box.innerHTML = `<div class="muted">${S.altErr ? "Não consegui procurar agora. Abra esta tela de novo para tentar." : "Procurando programas que têm versão mais leve…"}</div>`; return; }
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
    let l = null;
    try { l = await api.mem_alternatives(); } catch (e) { console.error(e); }
    if (!alive()) return;
    if (Array.isArray(l)) S.alts = l;
    S.altErr = !Array.isArray(l);
    paintAlts();
  }

  on("mem:deep", (d) => { S.deep = d; paintPf(); paintMma(); });

  // ----------------------------------------------------------------------------- tela
  async function load() {
    if (S.loading) return;
    S.loading = true; busy(1);
    let d = null;
    try { d = await api.mem_scan(); } catch (e) { console.error("mem_scan", e); } finally { S.loading = false; busy(-1); }
    take(d);                                              // se falhar, as outras leituras abaixo seguem e o relógio de 10 s tenta de novo
    if (!alive()) return;
    for (const paint of [paintRam, paintTop, paintApps]) {
      try { paint(); } catch (e) { console.error(paint.name, e); }
    }
    loadAlts();
    loadFree();
    loadHist();
    api.mem_deep();
  }

  return {
    mount(el) {
      el.innerHTML = head("Memória", "Veja como a RAM está dividida, quem pesa nela e quando ela apertou. Tudo dá pra desfazer.") + `<div class="scroll">
        ${card("m-ram", "Memória agora", "")}
        ${card("m-free", "Liberar memória", "")}
        ${card("m-top", "Quem mais usa agora", "")}
        ${card("m-hist", "Quando a RAM apertou", "")}
        <h2>Programas em segundo plano</h2><div class="card gm-memcard" id="m-apps"></div>
        ${card("m-alt", "Trocar por versões mais leves", "")}
        ${card("m-pf", "Arquivo de paginação", "")}
        ${card("m-mma", "Compressão de memória", "")}</div>`;
      $("#m-alt").classList.add("rc");          // mesmo visual das dicas do Início (recs.css)
      $("#m-alt").onclick = onAlt;
      paintRam(); paintFree(); paintTop(); paintHist(); paintApps(); paintAlts(); paintPf(); paintMma();
    },
    show() {
      load();
      clearInterval(S.timer);
      let n = 0;
      S.timer = setInterval(() => {                                   // RAM ao vivo; o histórico de apertos a cada minuto
        if (!alive()) { clearInterval(S.timer); S.timer = null; return; }
        refreshGroups();
        if (++n % 6 === 0) loadHist();
      }, 10000);
    },
    unmount() { clearInterval(S.timer); S.timer = null; if (!S.freeing) S.freeRes = null; },   // o resultado do Liberar não fica velho na volta
  };
})();
