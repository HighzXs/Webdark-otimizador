// Telas de ajustes: FPS, Input Lag, Sistema, Memória, Rede, Armazenamento e Privacidade.
// Junta os ajustes do usuário (tweaks_list, sem administrador) e os de sistema (systweaks_scan -> evento sys:state).
// Cada ajuste diz em que tela fica (screen), em que subtema (group) e o risco (risk: "", "medio", "alto").
// Desenho: resumo com anel no topo (#twsum); embaixo, os subtemas à esquerda (#twside) e, à direita (#twk),
// os ajustes do subtema escolhido. Cada ajuste tem um botão: Aplicar / Aplicado (passar o mouse mostra Desfazer).
// Estilo em web/tweaks.css (classes tw2-*). As classes .tw-grp/.tw-row ficam para Configurações, Saúde e BIOS.
const TW = (() => {
  // sel: subtema escolhido por tela (lembrado enquanto o app está aberto). fresh: acabou de aplicar; segura o
  // "Desfazer" até o mouse sair do botão. batch: "Aplicar os sem risco" rodando ({ screen, i, n }).
  const S = { user: null, sys: null, kind: "", trim: null, open: {}, busy: {}, fresh: {}, sel: {}, batch: null, log: "", opt: false };
  let active = null;                                   // { screen, sel, ring, anim } da tela aberta
  const subs = [];                                     // quem mais desenha com este estado (o Início)
  const changed = () => { paint(); subs.forEach((f) => f()); };
  const DISK_G = "Manutenção do disco";                // subtema extra da tela Armazenamento (TRIM e otimizar o C:)

  const ORDER = {
    fps: ["Jogos", "GPU"], input: ["Mouse e teclado", "Timer e kernel"], system: ["CPU e kernel", "Desempenho e interface", "Energia"],
    mem: ["Memória"], net: ["Rede"], storage: ["Armazenamento"],
    privacy: ["Telemetria e anúncios", "Serviços", "Programas instalados", "Explorer e barra de tarefas"],
  };
  function items(screen) {
    const u = (S.user || []).map((t) => ({ ...t, kind: "user", available: true }));
    const s = (S.sys || []).map((t) => ({ ...t, kind: "sys" }));
    return u.concat(s).filter((t) => t.screen === screen);
  }
  const find = (key) => (S.sys || []).find((t) => t.key === key) || (S.user || []).find((t) => t.key === key);

  function load(force) {                               // force: depois de aplicar algo, lê de novo (senão o Python reaproveita a leitura de até 2 min)
    api.tweaks_list().then((t) => { S.user = t || []; changed(); }).catch(() => { S.user = S.user || []; changed(); });
    api.systweaks_scan(!!force);
  }

  // ---- ícones dos subtemas: as chaves do ICON (core.js) e alguns desenhos próprios no mesmo traço
  const GP = {
    game: '<path d="M7.5 7.5h9a4.5 4.5 0 0 1 4.4 5.5l-.9 4.1a2.2 2.2 0 0 1-3.9.9L14.5 16h-5l-1.6 2a2.2 2.2 0 0 1-3.9-.9l-.9-4.1a4.5 4.5 0 0 1 4.4-5.5Z"/><path d="M8.5 10.3v3.4M6.8 12h3.4"/><circle cx="15.3" cy="11" r=".9"/><circle cx="17.3" cy="13" r=".9"/>',
    gpu: '<path d="M3 5v14"/><rect x="5.5" y="7" width="15.5" height="10" rx="1.5"/><circle cx="11" cy="12" r="2.6"/><path d="M16.5 10v4M18.5 10v4M8.5 17v2.5h6V17"/>',
    mouse: '<rect x="6" y="3" width="12" height="18" rx="6"/><path d="M12 7v3"/>',
    timer: '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 13.5l3-3M10 2.5h4M12 2.5V6"/>',
    ui: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 8.5h18"/><path d="m7 16 3-3 2.5 2 4.5-4.5"/>',
    eyeoff: '<path d="M4 4l16 16"/><path d="M9.9 5.2A9.8 9.8 0 0 1 12 5c5 0 8.5 4.6 9.5 7a13.4 13.4 0 0 1-2.6 3.8"/><path d="M6.4 6.5C4.4 7.9 3.1 10 2.5 12c1 2.4 4.5 7 9.5 7a9.7 9.7 0 0 0 5.2-1.5"/><path d="M10 10a3 3 0 0 0 4 4"/>',
    diskfix: '<rect x="3" y="12.5" width="18" height="8" rx="2"/><path d="M7 16.5h5"/><circle cx="17" cy="16.5" r=".9"/><path d="M17.5 6a5 5 0 0 0-9.3.8"/><path d="M17.8 2.8v3.4h-3.4"/>',
    dots: '<circle cx="6" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="18" cy="12" r="1"/>',
    check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  };
  const GICON = {
    "Jogos": "game", "GPU": "gpu", "Mouse e teclado": "mouse", "Timer e kernel": "timer", "CPU e kernel": "system",
    "Desempenho e interface": "ui", "Energia": "bolt", "Memória": "mem", "Rede": "net", "Armazenamento": "storage",
    "Telemetria e anúncios": "eyeoff", "Serviços": "settings", "Programas instalados": "apps", "Explorer e barra de tarefas": "folder",
    [DISK_G]: "diskfix",
  };
  const GI = (k, cls = "ico") => (GP[k]
    ? `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${GP[k]}</svg>`
    : ICON(k, cls));
  const gIcon = (g) => GICON[g] || "dots";
  const gname = (t) => t.group || "Outros";
  const pl = (n, one, many) => `${n} ${n === 1 ? one : many}`;

  const tags = (t) => (t.risk === "alto" ? '<span class="rk high">Risco alto</span>' : t.risk === "medio" ? '<span class="rk med">Risco médio</span>' : "")
    + (t.reboot ? '<span class="rk boot">Reiniciar</span>' : "")
    + (t.kind === "sys" && t.available && !isAdminNow() ? '<span class="rk adm">Administrador</span>' : "");

  // O aviso vem do Python em blocos "O QUE FAZ:\n...", "O QUE PODE DAR ERRADO:\n..."; vira título curto + texto.
  // O texto do Python ainda fala em "interruptor" (system.py e regtweaks.py); aqui o ajuste tem um botão, então troca.
  function warnHtml(t) {
    const txt = t.warning.replace(/\n\nQuer mesmo continuar\?$/, "").replace(/^RISCO (ALTO|MÉDIO)\.\n\n/, "").replace(t.name + "\n\n", "")
      .replace(/(COMO DESFAZER:\s*)desligue este mesmo interruptor\./i, "$1clique de novo no botão deste ajuste. Com o mouse em cima, Aplicado vira Desfazer.")
      .replace(/desligue este (mesmo )?interruptor/gi, "clique em Desfazer neste ajuste");
    return txt.split(/\n\n+/).map((blk) => {
      const m = /^([A-ZÁÉÍÓÚÂÊÔÃÕÇ ]{4,}):\s*\n?([\s\S]*)$/.exec(blk.trim());
      if (!m) return `<p>${esc(blk.trim())}</p>`;
      const h = m[1].charAt(0) + m[1].slice(1).toLowerCase();
      const body = m[2].trim();
      return `<p><b class="h">${esc(h)}</b>${esc(body.charAt(0).toUpperCase() + body.slice(1))}</p>`;
    }).join("");
  }

  // subtemas da tela aberta, na ordem de ORDER (os que não estão lá entram no fim). Indisponíveis não contam em n/on.
  function groupsOf(list) {
    const order = ORDER[active.screen] || [];
    const names = [...new Set(order.concat(list.map(gname)))].filter((g) => list.some((t) => gname(t) === g));
    const gs = names.map((name) => {
      const its = list.filter((t) => gname(t) === name), av = its.filter((t) => t.available);
      return { name, items: its, n: av.length, on: av.filter((t) => t.on).length, pend: av.filter((t) => !t.on).length };
    });
    if (active.screen === "storage") gs.push({ name: DISK_G, disk: true, items: [], n: 0, on: 0, pend: 0 });
    return gs;
  }
  // subtema aberto: o que você escolheu nesta visita; senão o lembrado; senão o primeiro com algo pendente (de preferência
  // um ajuste sem risco); senão o primeiro
  function pickSel(gs) {
    const has = (g) => g && gs.some((x) => x.name === g);
    const safePend = (g) => g.items.some((t) => t.available && !t.on && !t.risk && t.auto !== false);
    if (!has(active.sel)) active.sel = has(S.sel[active.screen]) ? S.sel[active.screen] : (gs.find(safePend) || gs.find((g) => g.pend > 0) || gs[0]).name;
    return active.sel;
  }
  function select(g) {
    if (!active || active.sel === g) return;
    active.sel = S.sel[active.screen] = g;
    active.anim = true;
    paint();
  }

  // ---- foco: redesenhar troca os botões; devolve o foco para o mesmo botão (ou para o que foi clicado)
  let wantFocus = null;
  function focusKey(root) {
    const a = document.activeElement;
    if (!a || a === document.body) return wantFocus;
    if (!root.contains(a)) return null;
    if (a.id) return { id: a.id };
    const r = a.closest("[data-k]");
    return r && a.dataset.a ? { k: r.dataset.k, a: a.dataset.a } : null;
  }
  function refocus(f) {
    if (!f) return;
    const el = f.id ? document.getElementById(f.id) : $(`#twlist [data-k="${CSS.escape(f.k)}"] [data-a="${f.a}"]`);
    if (!el || el.disabled) return;
    if (document.activeElement !== el) el.focus({ preventScroll: true });
    wantFocus = null;
  }

  // ---- resumo: anel com a % aplicada, X / Y, legenda e "Aplicar os sem risco"
  const SUM = `<section class="tw2-sum" id="twsum">
    <div class="tw2-ring"><svg viewBox="0 0 120 120" aria-hidden="true"><circle class="trk" cx="60" cy="60" r="52"/>
      <circle class="arc zero" cx="60" cy="60" r="52" pathLength="100" style="stroke-dashoffset:100"/></svg><div class="pc"></div></div>
    <div class="tw2-info"></div><div class="tw2-act"></div></section>`;

  function paintSum(list, gs, ready) {
    const box = $("#twsum");
    if (!box) return;
    const avail = list.filter((t) => t.available), n = avail.length, on = avail.filter((t) => t.on).length;
    const pct = ready && n ? Math.round((on / n) * 100) : 0;
    const arc = $(".arc", box);
    if (ready && !active.ring) { arc.getBoundingClientRect(); active.ring = true; }   // anel sai do zero na primeira vez
    arc.style.strokeDashoffset = String(100 - pct);
    arc.classList.toggle("zero", !pct);
    $(".pc", box).innerHTML = ready ? `<span><b>${pct}</b><small>%</small></span>` : "";
    box.setAttribute("aria-label", ready ? `${on} de ${n} ajustes aplicados (${pct}%)` : "Lendo este PC");
    const info = $(".tw2-info", box), act = $(".tw2-act", box);
    if (!ready) {
      info.innerHTML = '<div class="k">Ajustes aplicados</div><div class="ld">Lendo este PC…</div><div class="tw2-sk line"></div>';
      act.innerHTML = "";
      return;
    }
    const adm = isAdminNow();
    const sysN = avail.filter((t) => t.kind === "sys").length, boot = avail.filter((t) => t.reboot).length, na = list.length - n;
    const meta = [pl(gs.length, "subtema", "subtemas"),
      boot && `${boot} ${boot > 1 ? "pedem" : "pede"} reiniciar`,
      sysN && (adm ? `${sysN} ${sysN > 1 ? "precisam" : "precisa"} de administrador` : `<b class="care">${sysN} ${sysN > 1 ? "precisam" : "precisa"} de administrador</b>`),
      na && `${na} não ${na > 1 ? "existem" : "existe"} neste PC`].filter(Boolean);
    // o número do botão é o que vai ser aplicado de fato: sem administrador, os de sistema ficam de fora
    const safe = avail.filter((t) => !t.on && !t.risk && t.auto !== false), risky = avail.filter((t) => !t.on && t.risk).length;
    const doable = adm ? safe : safe.filter((t) => t.kind === "user"), needAdm = safe.length - doable.length;
    const running = S.batch && S.batch.screen === active.screen, admBtn = !running && !doable.length && needAdm > 0;
    info.innerHTML = `<div class="k">Ajustes aplicados</div>
      <div class="n"><strong>${on}</strong><span>/ ${n}</span></div>
      <p class="ln">Cada ajuste pode ser desfeito aqui mesmo.${sysN ? " Antes do primeiro ajuste de sistema, o WebDark pede ao Windows um ponto de restauração." : ""}</p>
      <div class="meta">${meta.map((m) => `<span>${m}</span>`).join("")}${!adm && sysN && !admBtn ? '<button class="link" id="twadmbtn">Reabrir como administrador</button>' : ""}</div>`;
    let st = "";
    if (running) st = `<button class="btn" id="twsafe" disabled>Aplicando ${S.batch.i} de ${S.batch.n}…</button>`;
    else if (doable.length) st = `<button class="btn" id="twsafe" ${S.batch ? 'disabled title="Espere terminar os ajustes da outra tela"' : ""}>Aplicar os sem risco (${doable.length})</button>`;
    else if (admBtn) st = '<button class="ghost" id="twadmbtn">Reabrir como administrador</button>';
    else if (n) st = `<span class="pill ok tw2-ok">${GI("check")}Tudo em ordem</span>`;
    const notes = [];
    if (needAdm) notes.push(doable.length ? `${needAdm === 1 ? "1 de sistema fica" : `${needAdm} de sistema ficam`} de fora: ${needAdm === 1 ? "precisa" : "precisam"} de administrador.`
      : `${needAdm === 1 ? "Falta 1 sem risco que precisa" : `Faltam ${needAdm} sem risco que precisam`} de administrador.`);
    if (risky) notes.push(doable.length || running ? `${risky === 1 ? "O com risco fica" : `Os ${risky} com risco ficam`} de fora: aplique um por um.`
      : `${risky === 1 ? "Falta 1 com risco" : `Faltam ${risky} com risco`}: aplique só se quiser, um por um.`);
    const note = notes.join(" ");
    act.innerHTML = `<div class="tw2-lg"><span><i class="a"></i>Aplicados <b>${on}</b></span><span><i></i>Disponíveis <b>${n - on}</b></span></div>
      ${st}${note ? `<div class="tw2-note">${note}</div>` : ""}`;
  }

  // ---- coluna da esquerda: um botão por subtema (ícone, nome, n/m ou um check, barrinha)
  function paintSide(side, gs, sel) {
    const sig = gs.map((g) => g.name).join("|");
    if (side.dataset.sig !== sig) {
      side.dataset.sig = sig;
      side.innerHTML = gs.map((g, i) => `<button class="tw2-g" role="tab" id="twg${i}" data-g="${esc(g.name)}" aria-controls="twk">
        ${GI(gIcon(g.name))}<span class="nm">${esc(g.name)}</span><span class="ct"></span>
        ${g.disk ? '<span class="cap">TRIM e otimização do C:</span>' : '<span class="mt"><i></i></span>'}</button>`).join("");
    }
    gs.forEach((g, i) => {
      const b = side.children[i], on = g.name === sel, ct = $(".ct", b);
      b.classList.toggle("sel", on);
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
      if (g.disk) {
        ct.innerHTML = S.trim === true ? GI("check") : S.trim === false ? '<i class="dot"></i>' : "";
        b.setAttribute("aria-label", `${g.name}: ${S.trim === true ? "TRIM ligado" : S.trim === false ? "TRIM desligado" : "TRIM e otimização do C:"}`);
        return;
      }
      const done = g.n > 0 && g.on === g.n;
      b.classList.toggle("done", done);
      ct.innerHTML = done ? GI("check") : g.n ? `${g.on}/${g.n}` : "";
      $(".mt i", b).style.width = (g.n ? (g.on / g.n) * 100 : 0) + "%";
      b.setAttribute("aria-label", g.n ? `${g.name}: ${g.on} de ${g.n} aplicados` : `${g.name}: não existe neste PC`);
    });
  }

  // ---- painel da direita: cabeçalho do subtema e uma linha por ajuste
  function row(t, icon) {
    const b = S.busy[t.key];
    let act;
    if (!t.available) act = '<span class="tw2-na">Não existe neste PC</span>';
    else if (b) act = `<button class="tw2-btn" data-a="tw" disabled>${b === "off" ? "Desfazendo…" : "Aplicando…"}</button>`;
    else if (t.on) act = `<button class="tw2-btn on ${S.fresh[t.key] ? "fresh" : ""}" data-a="tw" aria-label="${esc(t.name)}: aplicado. Clique para desfazer">
      <span class="a">${GI("check")}Aplicado</span><span class="b">Desfazer</span></button>`;
    else act = `<button class="tw2-btn" data-a="tw" aria-label="Aplicar: ${esc(t.name)}">Aplicar</button>`;
    const more = t.warning && t.available ? `<button class="tw2-more" data-a="more" aria-expanded="${!!S.open[t.key]}">${S.open[t.key] ? "Esconder detalhes" : "Mais detalhes"}</button>
      <div class="tw2-detail ${S.open[t.key] ? "open" : ""}" ${S.open[t.key] ? "" : "inert"}><div><div class="tw2-warn">${warnHtml(t)}</div></div></div>` : "";
    const lit = t.available && t.on;
    return `<div class="tw2-row ${t.available ? "" : "na"}" data-k="${esc(t.key)}">
      <div class="tw2-lead ${lit ? "on" : ""}">${GI(lit ? "check" : icon)}</div>
      <div class="tx"><div class="nm"><span>${esc(t.name)}</span>${tags(t)}</div><div class="ds">${esc(t.desc)}</div>${more}</div>
      <div class="ac">${act}</div></div>`;
  }
  function groupLine(g) {
    if (!g.n) return "Nenhum destes ajustes existe neste PC.";
    const av = g.items.filter((t) => t.available), risky = av.filter((t) => t.risk).length, boot = av.filter((t) => t.reboot).length;
    const na = g.items.length - g.n;
    return [`${g.on} de ${g.n} aplicados`, risky && `${risky} com risco`, boot && `${boot} ${boot > 1 ? "pedem" : "pede"} reiniciar`,
      na && `${na} não ${na > 1 ? "existem" : "existe"} neste PC`].filter(Boolean).join(" · ");
  }
  const phead = (g, line, extra = "") => `<div class="gi">${GI(gIcon(g.name))}</div>
    <div class="tt"><b>${esc(g.name)}</b><div class="muted">${line}</div></div>${extra}`;

  function paintPanel(g, ph, box) {
    if (g.disk) {
      ph.innerHTML = phead(g, "TRIM no SSD e desfragmentação no HD, no disco do sistema (C:).");
      if (!$("#twdisk")) { box.innerHTML = DISK; wireDisk(); }
      paintDisk();
      return;
    }
    const done = g.n > 0 && g.on === g.n;
    ph.innerHTML = phead(g, groupLine(g), done ? `<span class="pill ok tw2-ok">${GI("check")}Subtema completo</span>` : "");
    box.innerHTML = g.items.map((t) => row(t, gIcon(g.name))).join("");
  }

  function paint() {
    if (!active) return;
    const root = $("#tw2");
    if (!root) return;
    const f = focusKey(root);
    const list = items(active.screen);
    const ready = S.user !== null && S.sys !== null;
    const gs = ready ? groupsOf(list) : [];
    paintSum(list, gs, ready);
    const body = $("#twbody"), side = $("#twside"), panel = $("#twk"), ph = $("#twph"), box = $("#twlist");
    if (!ready || !gs.length) {
      body.classList.toggle("one", ready);
      side.dataset.sig = "";
      side.innerHTML = '<div class="tw2-sk"></div>'.repeat(3);
      ph.innerHTML = ready ? '<div class="tt"><b>Nada para ajustar aqui</b></div>'
        : '<div class="gi"></div><div class="tt"><b>Lendo este PC…</b><div class="muted">Vendo o que já está aplicado.</div></div>';
      box.innerHTML = ready ? '<div class="tw2-empty">Nenhum ajuste para esta tela neste PC.</div>' : '<div class="tw2-sk row"></div>'.repeat(4);
      return;
    }
    // a pesquisa pediu um ajuste: abre o subtema dele
    const wanted = S.want && gs.find((x) => x.items.some((t) => t.key === S.want));
    if (wanted) active.sel = wanted.name;
    const sel = pickSel(gs), g = gs.find((x) => x.name === sel);
    body.classList.toggle("one", gs.length < 2);          // um subtema só (Memória, Rede): o painel ocupa a largura toda
    paintSide(side, gs, sel);
    panel.setAttribute("aria-labelledby", "twg" + gs.indexOf(g));
    paintPanel(g, ph, box);
    if (active.anim) {
      active.anim = false;
      box.scrollTop = 0;
      [ph, box].forEach((e) => { e.classList.remove("in"); void e.offsetWidth; e.classList.add("in"); });
    }
    refocus(f);
    if (wanted) showWanted();
  }
  function showWanted() {
    const key = S.want;
    S.want = null;
    setTimeout(() => {                                   // depois da animação de entrada
      const r = $(`#twlist [data-k="${CSS.escape(key)}"]`);
      if (!r) return;
      r.scrollIntoView({ block: "nearest" });
      r.classList.add("sb-hit");
    }, 450);
  }
  function want(key) { S.want = key; paint(); }

  // ---- ligar/desligar um ajuste
  async function toggle(key) {
    const t = find(key);
    if (!t || S.busy[key]) return;
    const want = !t.on, isSys = (S.sys || []).includes(t);
    wantFocus = { k: key, a: "tw" };
    // "fresh" só nos do usuário: o clique foi no próprio botão, então o mouse ainda está em cima dele.
    // Nos de sistema o clique final é no "Aplicar" da confirmação, longe do botão.
    if (want && !isSys) S.fresh[key] = true; else delete S.fresh[key];
    if (!isSys) {
      S.busy[key] = want ? "on" : "off"; paint();
      let ok = false;
      try { ok = await api.tweak_set(key, want); } catch (e) { ok = false; }   // o Python deu erro: conta como falha
      S.busy[key] = false;
      if (ok) t.on = want;
      else { delete S.fresh[key]; toast(want ? "Não consegui aplicar." : "Não consegui desfazer."); }
      return changed();
    }
    if (needAdmin()) return;
    const lead = t.risk === "alto" ? '<p class="lead high">Risco alto.</p>' : t.risk === "medio" ? '<p class="lead med">Risco médio.</p>' : "";
    let mode = null;                                            // serviço: a pessoa escolhe parar ou desativar
    if (want) {
      const go_ = t.manual
        ? (mode = await choiceBox({ title: t.name, bodyHtml: lead + warnHtml(t), options: [
          { id: "Manual", label: "Só parar (Manual)", hint: "O Windows ainda pode ligar quando algo pedir. Alguns, como a impressora, podem não voltar sozinhos.", primary: true },
          { id: "Disabled", label: "Desativar", hint: "Fica desligado até você desfazer." }] }))
        : await confirmBox({ title: t.name, bodyHtml: lead + warnHtml(t) + "<p>Quer mesmo continuar?</p>", ok: "Aplicar", danger: t.risk === "alto" });
      if (!go_) {
        refocus(wantFocus);                                     // cancelou: o foco volta para o botão do ajuste
        wantFocus = null;
        return;
      }
    }
    S.busy[key] = want ? "on" : "off"; paint(); busy(1);
    let started = false;
    try { started = await api.systweak_set(key, want, mode); } catch (e) { started = false; }
    if (!started && S.busy[key]) { S.busy[key] = false; busy(-1); toast(want ? "Não consegui aplicar." : "Não consegui desfazer."); paint(); }
  }

  // "Aplicar os sem risco": só os sem risco, que existem neste PC e estão desligados. Um por vez.
  // Os de sistema só com administrador; cada um espera o seu sys:applied (com tempo limite).
  const waiters = {};
  function waitApplied(key, ms) {
    return new Promise((res) => {
      const tm = setTimeout(() => { delete waiters[key]; res(null); }, ms);
      waiters[key] = (d) => { clearTimeout(tm); delete waiters[key]; res(d); };
    });
  }
  async function applySafe() {
    if (!active || S.batch) return;
    const scr = active.screen, adm = isAdminNow();
    const safe = items(scr).filter((t) => t.available && !t.on && !t.risk && t.auto !== false);
    const todo = safe.filter((t) => adm || t.kind === "user"), skip = safe.filter((t) => !adm && t.kind === "sys");
    if (!safe.length) return;
    if (!todo.length) { needAdmin(); return; }
    const ul = (l) => `<ul class="tw2-dl">${l.map((t) => `<li>${esc(t.name)}${t.reboot ? '<span class="rk boot">Reiniciar</span>' : ""}</li>`).join("")}</ul>`;
    const body = `<p>${todo.length === 1 ? "Este ajuste vai ser aplicado:" : `Estes ${todo.length} ajustes vão ser aplicados, um por vez:`}</p>${ul(todo)}`
      + (skip.length ? `<p>${skip.length === 1 ? "Este fica de fora porque precisa de administrador:" : `Estes ${skip.length} ficam de fora porque precisam de administrador:`}</p>${ul(skip)}` : "")
      + (todo.some((t) => t.kind === "sys") ? "<p>Antes do primeiro ajuste de sistema, o WebDark pede ao Windows um ponto de restauração. Isso pode levar alguns minutos.</p>" : "")
      + "<p>Ajustes com risco nunca entram aqui. Qualquer um destes pode ser desfeito depois, no botão dele.</p>";
    if (!await confirmBox({ title: "Aplicar os ajustes sem risco", bodyHtml: body, ok: todo.length === 1 ? "Aplicar" : `Aplicar os ${todo.length}` })) return;

    S.batch = { screen: scr, i: 0, n: todo.length };
    const res = { ok: 0, fail: [], late: 0, left: 0, boot: false, rp: "" };
    changed();
    try {
      for (const t0 of todo) {
        // um de sistema não respondeu a tempo: ele ainda pode estar rodando, então não começa outro por cima
        if (res.late) { res.left++; continue; }
        S.batch.i++;
        const k = t0.key, t = find(k);
        if (!t || S.busy[k]) continue;                            // sumiu da lista ou está sendo mudado pelo botão dele
        if (t.on) { res.ok++; continue; }                         // aplicado à mão no meio do caminho
        if (t0.kind === "user") {
          S.busy[k] = "on"; paint();
          let ok = false;
          try { ok = await api.tweak_set(k, true); } catch (e) { ok = false; }   // o Python deu erro: conta como falha
          S.busy[k] = false;
          if (ok) { t.on = true; res.ok++; } else res.fail.push(t.name);
          changed();
          continue;
        }
        S.busy[k] = "on"; busy(1); paint();
        // até 5 min para cada um: antes de aplicar, o Python pode tentar o ponto de restauração (até 4 min)
        const wait = waitApplied(k, 300000);
        let started = false;
        try { started = await api.systweak_set(k, true); } catch (e) { started = false; }
        if (!started && waiters[k]) { S.busy[k] = false; busy(-1); waiters[k]({ key: k, ok: false, msg: "" }); changed(); }
        const d = await wait;
        if (!d) res.late++;
        else if (d.ok) {
          res.ok++;
          if (t0.reboot) res.boot = true;
          const rp = (d.note || "").replace("Reinicie o PC para valer.", "").trim();
          if (rp) res.rp = rp;
        } else res.fail.push(t0.name);
      }
    } finally {                                                   // sempre solta o botão, mesmo se algo der erro no meio
      S.batch = null;
      changed();
      const out = [pl(res.ok, "ajuste aplicado", "ajustes aplicados")];
      if (res.fail.length) out.push(`${res.fail.length === 1 ? "1 não deu certo" : `${res.fail.length} não deram certo`}: ${res.fail.join(", ")}`);
      if (res.late) out.push(`${res.late} ainda sem resposta${res.left ? `; parei antes de ${pl(res.left, "outro", "outros")}` : ""}`);
      if (skip.length) out.push(`${skip.length === 1 ? "1 ficou" : `${skip.length} ficaram`} de fora por falta de administrador`);
      let msg = out.join(". ") + ".";
      if (res.rp) msg += /^(Ponto de restauração criado|Já existe)/.test(res.rp) ? " " + res.rp : " O ponto de restauração não foi criado.";
      if (res.boot) msg += " Reinicie o PC para valer.";
      toast(msg);
    }
  }

  on("sys:state", (d) => { S.sys = d.items; S.kind = d.kind; S.trim = d.trim; changed(); });
  on("sys:applied", (d) => {
    const t = (S.sys || []).find((x) => x.key === d.key), w = waiters[d.key];
    if (S.busy[d.key]) { S.busy[d.key] = false; busy(-1); }
    if (t && d.ok) t.on = d.on;
    if (w) w(d);                                                 // "Aplicar os sem risco" junta tudo num aviso só
    else if (t) toast(d.ok ? `${t.name}: ${d.on ? "aplicado" : "desfeito"}.${d.note ? " " + d.note : ""}` : "Não consegui mudar: " + d.msg);
    if (t || w) changed();
  });

  // ---- disco do sistema (subtema "Manutenção do disco" da tela Armazenamento): TRIM e otimizar unidade
  function paintDisk() {
    const box = $("#twdisk");
    if (!box) return;
    const k = { SSD: "SSD", HDD: "HD" }[S.kind] || "tipo de disco desconhecido";
    $("#trimtxt").textContent = S.trim === null ? `Disco do sistema: ${k}. Não consegui ler o estado do TRIM.` :
      S.trim ? `Disco do sistema: ${k}. O TRIM está ligado, como deve ser.` : `Disco do sistema: ${k}. O TRIM está desligado; em SSD isso deixa o disco mais lento com o tempo.`;
    $("#trimon").hidden = S.trim !== false;
    $("#opt").disabled = S.opt;
    $("#plog").hidden = !S.log;
    $("#plog").textContent = S.log;
  }
  on("perf:log", (l) => { S.log += l + "\n"; paintDisk(); });
  on("perf:opt_done", () => { S.opt = false; busy(-1); S.log += "Terminou.\n"; paintDisk(); });

  const DISK = `<div id="twdisk"><div class="tw2-row wide"><div class="tw2-lead">${GI("storage")}</div>
    <div class="tx"><div class="nm"><span>TRIM e otimização do C:</span></div><div class="ds" id="trimtxt">Lendo…</div>
      <div class="tools tw2-tools"><button class="ghost sm" id="trimon" hidden>Ligar o TRIM</button><button class="ghost sm" id="opt">Otimizar o C: agora</button></div>
      <div class="logbox tw2-log" id="plog" hidden></div></div></div></div>`;

  function wireDisk() {
    $("#trimon").onclick = async () => {
      if (needAdmin()) return;
      if (!await confirmBox({ title: "Ligar o TRIM?", body: "O TRIM avisa o SSD quais blocos não são mais usados. Só faz sentido em SSD e normalmente já vem ligado.\n\nPara desligar de novo: fsutil behavior set DisableDeleteNotify 1", ok: "Ligar" })) return;
      toast((await api.trim_enable()) ? "TRIM ligado." : "Não consegui ligar o TRIM."); api.systweaks_scan(true);
    };
    $("#opt").onclick = async () => {
      if (needAdmin()) return;
      const body = S.kind === "SSD" ? "Vou rodar o TRIM no SSD (C:). É rápido e seguro." :
        S.kind === "HDD" ? "Seu disco é um HD, então vou DESFRAGMENTAR o C:.\n\nDemora de minutos a horas, o PC fica lento nesse tempo e você não deve desligar nem fechar o programa até terminar." :
        "Não sei se é SSD ou HD, então só vou ANALISAR o C: (não muda nada).";
      if (!await confirmBox({ title: "Otimizar o C:", body, ok: "Continuar", danger: S.kind === "HDD" })) return;
      S.opt = true; S.log += "Otimizando o C:… não feche o programa.\n"; busy(1); paintDisk(); api.optimize_disk();
    };
  }

  // ---- fábrica de telas
  function screen(id, title, sub) {
    return {
      mount(el) {
        active = { screen: id, sel: null, ring: false, anim: false };
        wantFocus = null;
        for (const k in S.fresh) delete S.fresh[k];          // ao abrir a tela, "Aplicado" já pode virar "Desfazer"
        const head = INTAB ? `<div class="muted tabsub">${sub}</div>` : `<div class="tw2-head"><h1>${title}</h1><div class="muted">${sub}</div></div>`;
        el.innerHTML = `${head}<div class="tw2" id="tw2">${SUM}${id === "storage" ? '<div class="tw2-viz" id="diskviz"></div>' : ""}
          <div class="tw2-body" id="twbody"><div class="tw2-side" id="twside" role="tablist" aria-orientation="vertical" aria-label="Subtemas"></div>
            <section class="tw2-panel" id="twk" role="tabpanel"><div class="tw2-ph" id="twph"></div><div class="tw2-list" id="twlist"></div></section></div></div>`;
        const root = $("#tw2");
        root.onclick = (e) => {
          const g = e.target.closest("[data-g]");
          if (g) return select(g.dataset.g);
          if (e.target.closest("#twsafe")) return applySafe();
          if (e.target.closest("#twadmbtn")) { const b = document.getElementById("adminBtn"); if (b) b.click(); return; }
          const a = e.target.closest("[data-a]"), r = e.target.closest("[data-k]");
          if (!a || !r) return;
          if (a.dataset.a === "tw") toggle(r.dataset.k);
          if (a.dataset.a === "more") {
            const open = S.open[r.dataset.k] = !S.open[r.dataset.k];
            a.setAttribute("aria-expanded", open);
            a.textContent = open ? "Esconder detalhes" : "Mais detalhes";
            const detail = $(".tw2-detail", r);
            detail.inert = !open;
            detail.classList.toggle("open", open);
          }
        };
        // "Aplicado" só vira "Desfazer" depois que o mouse (ou o foco) sai do botão que acabou de aplicar
        const unfresh = (e) => {
          const b = e.target.closest && e.target.closest(".tw2-btn.fresh");
          if (!b || !b.isConnected || (e.relatedTarget && b.contains(e.relatedTarget))) return;
          b.classList.remove("fresh");
          const r = b.closest("[data-k]");
          if (r) delete S.fresh[r.dataset.k];
        };
        root.addEventListener("mouseout", unfresh);
        root.addEventListener("focusout", unfresh);
        // setas para cima/baixo trocam de subtema (lista de abas vertical)
        $("#twside").onkeydown = (e) => {
          const step = { ArrowDown: 1, ArrowUp: -1, Home: "first", End: "last" }[e.key];
          if (!step) return;
          const tabs = $$("[data-g]", $("#twside")), i = tabs.indexOf(document.activeElement);
          if (i < 0) return;
          e.preventDefault();
          const j = step === "first" ? 0 : step === "last" ? tabs.length - 1 : (i + step + tabs.length) % tabs.length;
          select(tabs[j].dataset.g);
          tabs[j].focus();
        };
        paint();
        if (id === "storage" && window.DISKVIZ) window.DISKVIZ.mount($("#diskviz"));
      },
      show() { load(); },
      unmount() {
        if (id === "storage" && window.DISKVIZ) window.DISKVIZ.unmount();
        active = null; wantFocus = null; S.want = null;
      },
    };
  }
  return { screen, load, items, want, state: S, watch: (f) => subs.push(f) };
})();

Pages.fpsadj = TW.screen("fps", "FPS", "Ajustes do Windows que mexem no FPS e na fluidez dos jogos.");
Pages.input = TW.screen("input", "Input Lag", "Mouse, teclado e o relógio do Windows: menos atraso entre o clique e a tela.");
Pages.sysadj = TW.screen("system", "Sistema", "CPU, interface e energia.");
Pages.memadj = TW.screen("mem", "Memória", "Como o Windows usa a memória RAM e o arquivo de paginação.");
Pages.netadj = TW.screen("net", "Rede", "Ajustes de registro e da placa de rede.");
Pages.storage = TW.screen("storage", "Armazenamento", "SSD, NTFS e o que o Windows grava no disco sem você ver.");
Pages.privacy = TW.screen("privacy", "Privacidade", "Telemetria, serviços que rodam à toa e o Explorador de Arquivos.");
