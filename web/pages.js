// Telas: Início, Saúde > Ao vivo, Espaço > Arquivos grandes, Ajustes. As outras ficam em pages2.js e pages3.js.
const SpaceTabs = {};

Pages._soon = (id) => ({
  mount(el) {
    const [, label] = NAV_ITEMS.find((n) => n[0] === id);
    el.innerHTML = `<div class="soon-card card">${ICON(id, "ico big")}<h1 style="margin:8px 0">${label}</h1>
      <p class="muted">Esta tela está sendo feita e chega numa das próximas versões.</p></div>`;
  },
});

// ================================================================== INÍCIO
// Fila do que fazer + 4 cartões. A fila vem de Api.home_state() (fila.py, evento "home:state"); o passo dos ajustes
// sem risco é montado aqui, com o estado das telas de ajustes (TW). Nada é feito sem uma confirmação.
Pages.home = (() => {
  const st = { data: null, opt: null, optRes: null, cleaning: null, watching: false, timer: null, later: [], html: "" };
  const AREAS = [["fps", "FPS"], ["input", "Input Lag"], ["system", "Sistema"], ["mem", "Memória"], ["net", "Rede"], ["storage", "Armazenamento"], ["privacy", "Privacidade"]];
  const MAX = 5;
  const ready = () => TW.state.user !== null && TW.state.sys !== null;
  // o que o passo dos ajustes ligaria agora (mesma regra do Python: sem risco, existe no PC, desligado)
  const pending = () => AREAS.flatMap(([id]) => TW.items(id)).filter((t) => !t.risk && t.auto !== false && t.available && !t.on
    && !(st.data && st.data.tried && st.data.tried.includes(t.key)));      // já tentado pelo Início e não ficou: não insiste
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  const mb = (n) => (n >= 1024 ? (n / 1024).toFixed(1).replace(".", ",") + " GB" : Math.round(n) + " MB");

  // ---- a fila
  function queue() {
    const d = st.data;
    if (!d) return [];
    const list = d.steps.slice(), p = ready() ? pending() : [];
    if (st.opt || (p.length && !d.snoozed.includes("tweaks"))) {
      const boot = p.filter((t) => t.reboot).length;
      const at = list.findIndex((s) => s.kind === "startup");
      list.splice(at < 0 ? list.length : at, 0, { id: "tweaks", kind: "tweaks", btn: "Ligar",
        title: st.opt ? "Ligando os ajustes sem risco" : `Ligar ${plural(p.length, "ajuste", "ajustes")} sem risco`,
        text: `Deixam o Windows mais leve para jogos. Dá para desfazer cada um.${boot ? " Alguns valem depois de reiniciar." : ""}` });
    }
    return list;
  }
  const icon = (s) => s.id.startsWith("disk:") || s.id === "full" ? "storage"
    : ({ stutter: "fps", limit: "speed", hot: "speed", reboot: "refresh", boot: "bolt", close: "apps", clean: "space", tweaks: "settings", startup: "bolt" })[s.id] || "heart";
  const progress = (s) => s.id === "clean" ? st.cleaning : s.id === "tweaks" && st.opt
    ? { pct: st.opt.n ? (st.opt.i / st.opt.n) * 100 : 0, text: st.opt.i ? `${st.opt.i} de ${st.opt.n}: ${st.opt.name}` : st.opt.name } : null;

  function stepHtml(s, i) {
    const run = progress(s);
    const tone = s.id.startsWith("disk:") ? "bad" : s.kind === "problem" || s.id === "full" ? "care" : "";
    const fail = s.id === "tweaks" && st.optRes && st.optRes.failed.length
      ? ` <button class="link" data-a="fail">${st.optRes.failed.length} não ${st.optRes.failed.length === 1 ? "deu" : "deram"} certo da última vez</button>` : "";
    return `<div class="card hm-step ${i === 0 ? "first" : ""}" data-id="${esc(s.id)}">
      <span class="hm-badge ${tone}">${ICON(icon(s))}<em>${i + 1}</em></span>
      <div class="hm-t"><b>${esc(s.title)}</b><div class="muted">${esc(run ? run.text : s.text)}${fail}</div>
        ${run ? `<div class="bar" role="progressbar" aria-valuenow="${Math.round(run.pct)}"><i style="width:${run.pct}%"></i></div>` : ""}</div>
      <div class="hm-act">${s.btn ? `<button class="${i === 0 ? "btn" : "ghost"}" data-a="do" ${run || st.opt || st.cleaning ? "disabled" : ""}>${esc(s.btn)}</button>` : ""}
        <button class="link" data-a="more">Saber mais</button>${run ? "" : '<button class="link" data-a="later">Agora não</button>'}</div></div>`;
  }

  function queueHtml() {
    const d = st.data, list = queue(), scanning = !d || d.scanning || !ready();
    const hero = (cls, ic, title, text) => `<div class="card hm-empty"><span class="hm-badge ${cls}">${ICON(ic)}</span><div><b>${title}</b><div class="muted">${text}</div></div></div>`;
    if (!list.length) {
      if (scanning) return hero("", "refresh", "Olhando o PC…", "Vendo o que dá para melhorar. Leva alguns segundos.");
      return hero("ok", "check", "Tudo certo", "Nada para fazer agora." + (d.snoozed.length ? " Os passos que você adiou voltam em alguns dias." : ""));
    }
    const rest = list.length - MAX;
    return list.slice(0, MAX).map(stepHtml).join("")
      + (rest > 0 ? `<div class="muted hm-more">E mais ${plural(rest, "coisa", "coisas")}, que ${rest === 1 ? "aparece" : "aparecem"} quando você resolver as de cima.</div>` : "")
      + (scanning ? '<div class="muted hm-more">Ainda olhando o PC…</div>' : "");
  }

  function dockHtml() {
    const dock = st.data && st.data.dock;
    if (!dock) return "";
    const adopt = dock.mode === "adopt";
    return `<div class="card hm-promo"><div class="hm-t"><b>${adopt ? "Você já usa a dock: deixe o WebDark cuidar dela" : "Dock e barra do topo estilo macOS"} <span class="tag q">Beta</span></b>
        <div class="muted">${adopt ? "O WebDark pode trocar pela que vem junto, com os seus ajustes, e passar a mudar as opções na tela Dock." : "A Lumina vem dentro do WebDark. Ainda está em teste e só liga se você pedir."}</div></div>
      <div class="hm-act"><button class="ghost sm" data-a="dock">${adopt ? "Ver" : "Conhecer"}</button><button class="link" data-a="dock_later">Agora não</button><button class="link" data-a="dock_never">Nunca sugerir</button></div></div>`;
  }

  // ---- os 4 cartões
  function cardsHtml() {
    const c = st.data && st.data.cards;
    const card = (to, label, level, value, sub) => `<button class="card hm-card ${level}" data-to="${to}"><span>${label}</span><b>${value}</b><small>${esc(sub || "")}</small></button>`;
    if (!c) return ["Temperatura", "Disco do Windows", "Travadas", "Para ligar o PC"].map((l) => card("", l, "off", "…", "Lendo")).join("");
    const t = c.temp, deg = (n) => Math.round(n) + " °C";
    // o PC está segurando o processador? (limite.py) Sem leitura: não diz nem que sim nem que não
    const cpu = t.limited === true ? "CPU limitada agora" : t.limited === false ? "CPU sem limite" : "processador";
    const temp = t.cpu !== null && t.cpu !== undefined ? [deg(t.cpu), cpu + (t.gpu != null ? ` · GPU ${deg(t.gpu)}` : "")]
      : t.gpu !== null && t.gpu !== undefined ? [deg(t.gpu), "placa de vídeo"] : ["–", "este PC não informa"];
    return card("protect/security", "Temperatura", t.level, temp[0], temp[1])
      + card("space/dirs", "Disco do Windows", c.disk.level, c.disk.free != null ? fmt(c.disk.free) + " livres" : "–", c.disk.note)
      + card("protect/travadas", "Travadas", c.stutter.level, String(c.stutter.week), c.stutter.week === 1 ? "nesta semana" : "nos últimos 7 dias")
      + card("apps/start", "Para ligar o PC", c.boot.level, c.boot.s != null ? Math.round(c.boot.s) + " s" : "–", c.boot.s != null ? "última vez que ligou" : c.boot.msg || "lendo");
  }

  function paint() {
    const box = $("#hm-queue");
    if (!box) return;
    const hint = window.INFO && window.INFO.menu_hint && !window.INFO.full_menu;
    const html = [hint ? '<div class="card hm-promo"><div class="hm-t"><b>O menu agora é curto</b><div class="muted">As outras telas continuam aqui: use “Menu completo” no pé do menu.</div></div><div class="hm-act"><button class="ghost sm" data-a="hint">Entendi</button></div></div>' : "",
      queueHtml(), dockHtml()].join("");
    const cards = cardsHtml();
    if (st.html !== html + cards || !box.firstChild) {           // só redesenha quando muda (não pisca nem perde o foco)
      st.html = html + cards;
      box.innerHTML = html;
      $("#hm-cards").innerHTML = cards;
    }
  }

  async function load(again = "") {
    st.data = await api.home_state(true, again);
    paint();
  }
  const drop = (id) => { if (st.data) st.data.steps = st.data.steps.filter((s) => s.id !== id); };

  // ---- cada passo mostra o que vai fazer e só age depois do "sim"
  const PICK = {
    close: { title: "Fechar programas", ok: "Fechar", warn: "O que não foi salvo neles se perde. Os que estão sem marca podem ter janela aberta: marque só o que pode fechar.",
      gain: (l) => `Libera cerca de ${mb(l.reduce((a, x) => a + x.ram_mb, 0))} de memória.`, side: (x) => mb(x.ram_mb) },
    clean: { title: "Limpar o disco", ok: "Limpar", warn: "Documentos, fotos e senhas não são tocados. O que sai daqui não volta.",
      gain: (l) => `Libera ${fmt(l.reduce((a, x) => a + x.size, 0))}.`, side: (x) => fmt(x.size) },
    startup: { title: "Tirar da inicialização", ok: "Tirar", warn: "Eles continuam instalados. Dá para religar em Apps, Inicialização.",
      gain: (l) => `${plural(l.length, "programa deixa", "programas deixam")} de abrir junto com o PC.`, side: () => "" },
  };
  async function pick(s) {
    const cfg = PICK[s.kind];
    const rows = s.items.map((x, i) => `<div class="hm-row"><label><input type="checkbox" data-i="${i}" ${x.checked ? "checked" : ""}><span>${esc(x.name)}${x.note ? `<small>${esc(x.note)}</small>` : ""}</span></label>
      <em>${cfg.side(x)}</em>${s.kind === "close" ? `<button class="link" data-never="${esc(x.exe)}">Nunca sugerir</button>` : ""}</div>`).join("");
    const answer = confirmBox({ title: cfg.title, ok: cfg.ok, bodyHtml: `<div class="hm-list">${rows}</div><p class="hm-gain" id="hm-gain"></p><p class="muted">${cfg.warn}</p>` });
    const m = $("#modal"), checked = () => $$("input[data-i]:checked", m).map((i) => s.items[+i.dataset.i]);
    const sum = () => { const l = checked(); $("#hm-gain").textContent = l.length ? cfg.gain(l) : "Nada marcado."; $('[data-r="1"]', m).disabled = !l.length; };
    m.onchange = sum;
    $$("[data-never]", m).forEach((b) => (b.onclick = async () => {
      await api.rec_act("heavy:" + b.dataset.never, "never");
      const row = b.closest(".hm-row");
      $("input", row).checked = false; row.remove(); sum(); load("close");
    }));
    sum();
    const yes = await answer;
    m.onchange = null;
    if (!yes) return;
    const list = checked();
    if (s.kind === "clean") {
      st.cleaning = { pct: 0, text: "Começando…" }; busy(1); paint();
      return api.quick_clean(list.map((x) => x.key));
    }
    busy(1);
    try {
      const r = s.kind === "close" ? await api.home_close(list.map((x) => x.exe)) : await api.home_startup(list.map((x) => x.key));
      toast(r.msg);
      if (r.ok) drop(s.id);
    } finally { busy(-1); }
    paint();
    load(s.kind);
  }
  on("home:state", (d) => { st.data = d; paint(); });
  on("clean:step", (d) => { st.cleaning = { pct: (d.i / d.n) * 100, text: `Limpando: ${d.name}` }; paint(); });
  on("clean:done", (d) => {
    st.cleaning = null; busy(-1);
    toast(d.error ? "A limpeza parou no meio. Tente de novo." : `${fmt(d.freed)} liberados.`);
    if (!d.error) drop("clean");
    paint();
    load("junk");
    api.info().then((i) => (window.INFO = i));
  });

  // ---- ajustes sem risco
  async function optimize() {
    const p = pending(), admin = isAdminNow(), mine = p.filter((t) => t.kind === "user");
    let list = p;
    if (!admin && mine.length < p.length) {
      const c = await choiceBox({ title: "Ligar os ajustes sem risco", body: `${p.length - mine.length} dos ${p.length} ajustes mexem no sistema e precisam de administrador.`,
        options: [{ id: "admin", label: "Reabrir como administrador", hint: `Recomendado: liga todos os ${p.length}.`, primary: true }]
          .concat(mine.length ? [{ id: "user", label: `Ligar só ${mine.length === 1 ? "o 1" : "os " + mine.length} do seu usuário`, hint: "Não precisam de administrador." }] : []) });
      if (!c) return;
      if (c === "admin") return $("#adminBtn").click();
      list = mine;
    }
    const by = AREAS.map(([id, name]) => [name, list.filter((t) => t.screen === id).length]).filter(([, n]) => n);
    const boot = list.filter((t) => t.reboot).length, sys = list.some((t) => t.kind === "sys");
    const body = `<p>Vou ligar <b>${plural(list.length, "ajuste", "ajustes")} sem risco</b>, um por um:</p>
      <p>${by.map(([n, k]) => `${esc(n)} ${k}`).join(" · ")}</p>
      <p>Ajustes de risco médio ou alto não entram.${sys ? " Antes, crio um ponto de restauração." : ""}${boot ? ` ${boot} ${boot === 1 ? "pede" : "pedem"} reiniciar o PC.` : ""}
      Dá para desfazer cada um no botão dele, na tela de cada ajuste.</p>`.replace(/\s*\n\s*/g, " ");
    if (!await confirmBox({ title: "Ligar os ajustes sem risco", bodyHtml: body, ok: "Ligar" })) return;
    st.optRes = null; st.opt = { i: 0, n: list.length, name: "Começando…" }; busy(1); paint();
    if (!await api.optimize_all()) { st.opt = null; busy(-1); toast("Já tem uma otimização rodando."); paint(); }
  }
  on("opt:progress", (d) => { st.opt = d; paint(); });
  on("opt:done", (d) => {
    st.opt = null; st.optRes = d; busy(-1);
    toast(`${plural(d.applied.length, "ajuste ligado", "ajustes ligados")}.${d.reboot ? " Reinicie o PC para alguns valerem." : ""}${d.note ? " " + d.note : ""}`);
    TW.load(true);
    paint();
  });

  // ---- "Saber mais": o que é, o que o botão faz e o que pode dar errado
  const MORE = {
    stutter: "O WebDark anota o que o PC fazia em cada travada. O botão só abre a lista, com a causa mais provável e o que fazer. Não muda nada.",
    limit: "O próprio Windows avisa quando o PC segura a velocidade do processador, quase sempre por calor ou falta de energia. Limpar a ventoinha e usar o carregador costuma resolver. O botão só abre a tela de temperatura.",
    hot: "Só aparece quando a média de 5 minutos passa de 90 °C no processador ou 85 °C na placa de vídeo. Um pico rápido não conta. O botão só abre a tela de temperatura.",
    reboot: "Reiniciar termina atualizações pendentes e limpa o que foi se acumulando. O WebDark não reinicia sozinho.",
    boot: "O tempo é medido pelo Windows. O botão mostra o que abre junto com ele.",
    close: "Fecha só o que você deixar marcado, depois de confirmar. O que não foi salvo nesses programas se perde. Eles continuam instalados.",
    clean: "Apaga só os itens marcados: temporários, o que está na lixeira há mais de 30 dias e sobras do Windows. Cache de navegador e de aplicativos não entra. O que sai não volta.",
    tweaks: "Ajustes do Windows marcados como sem risco. Cada um pode ser desfeito na tela dele. O que não ficar ligado não é oferecido de novo por 30 dias.",
    startup: "Tira da inicialização, sem desinstalar. Dá para religar em Apps, Inicialização.",
    full: "Mostra quais pastas ocupam mais espaço. Não apaga nada.",
  };
  function more(s) {
    const names = s.id === "tweaks" ? pending().map((t) => t.name) : (s.items || []).map((x) => x.name);
    confirmBox({ title: s.title, ok: "Entendi", cancel: "Voltar",
      bodyHtml: `<p>${esc(s.text)}</p><p>${esc(MORE[s.id] || "O Windows avisou sobre o disco. O botão só abre os detalhes. Vale guardar uma cópia do que é importante.")}</p>`
        + (names.length ? `<p class="muted">${names.map(esc).join(" · ")}</p>` : "") });
  }

  async function onClick(e) {
    const to = e.target.closest("[data-to]");
    if (to) { if (to.dataset.to) go(...to.dataset.to.split("/")); return; }
    const b = e.target.closest("[data-a]");
    if (!b) return;
    const a = b.dataset.a;
    if (a === "hint") { window.INFO.menu_hint = false; api.ui_hint_seen(); return paint(); }
    if (a === "dock") return go("dock");
    if (a === "dock_later" || a === "dock_never") {
      await api.rec_act("dock:lumina", a === "dock_later" ? "dismiss" : "never");
      st.data.dock = null;
      return paint();
    }
    const row = b.closest("[data-id]"), s = row && queue().find((x) => x.id === row.dataset.id);
    if (!s) return;
    if (a === "more") return more(s);
    if (a === "later") {
      drop(s.id);
      if (s.id === "tweaks") st.data.snoozed = st.data.snoozed.concat("tweaks");
      paint();
      st.data = await api.home_snooze(s.id);
      return paint();
    }
    if (a === "fail") return confirmBox({ title: "O que não deu certo", ok: "Fechar", cancel: "Voltar",
      bodyHtml: st.optRes.failed.map((x) => `<p><b class="h">${esc(x.name)}</b>${esc(x.msg || "Sem detalhe.")}</p>`).join("") });
    if (s.go) return go(...s.go);
    if (s.id === "tweaks") return optimize();
    pick(s);
  }

  return {
    mount(el) {
      el.innerHTML = `
        <div><h1>Início</h1><div class="muted">O que fazer agora para o PC ficar melhor, do mais importante para o menos.</div></div>
        <div class="scroll hm"><div id="hm-score"></div><div id="hm-cards" class="hm-cards"></div><div id="hm-queue" class="hm-queue"></div></div>`;
      el.onclick = onClick;
      st.html = "";
      if (!st.watching) { st.watching = true; TW.watch(paint); }
      paint();
      api.score_state().then((s) => {
        const box = $("#hm-score", el);
        if (box && s) box.innerHTML = Score.card(s).replace(/<\/div>$/, `<div><button class="ghost sm" id="hm-measure">${s.points ? "Medir de novo" : "Medir agora"}</button></div></div>`);
        if (box && s) $("#hm-measure", box).onclick = () => go("protect", "bench");
      });
      // o que já foi lido aparece na hora; a leitura pesada espera a entrada da tela acabar
      api.home_state(false).then((d) => { st.data = st.data && !st.data.scanning ? st.data : d; paint(); });
      st.later = [later(() => load(), SETTLE + 600)];
      st.timer = setInterval(() => { if (!document.hidden && !st.opt && !st.cleaning) load(); }, 30000);
    },
    show() { st.later.push(later(() => { if (!st.opt) TW.load(); }, SETTLE)); },
    unmount() {
      clearInterval(st.timer);
      st.later.forEach((cancel) => cancel()); st.later = [];
    },
    info() { paint(); },
  };
})();

// ================================================================== SAÚDE > AO VIVO
// CPU, memória, disco e ping agora, e a ficha técnica do PC.
Pages.live = (() => {
  const st = { hist: { cpu: [], ram: [], disk: [], ping: [] }, lastIo: null, pinging: false, specs: null, later: [] };
  const sparkMotion = new Map();
  // ---- ao vivo
  const SPARK_SIZE = 30;
  const sparkMax = (key, values) => key === "cpu" || key === "ram" ? 100 : Math.max(1, ...values);
  function drawSpark(line, points, top, shift = 0, reveal = 1) {
    const pts = points.map((v, i) => {
      const x = (i + shift - (i === points.length - 1 ? 1 - reveal : 0)) * 100 / (SPARK_SIZE - 1);
      const value = i === points.length - 1 && i > 0 ? points[i - 1] + (v - points[i - 1]) * reveal : v;
      const y = 28 - Math.min(1, value / top) * 26;
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    });
    line.setAttribute("points", pts.join(" "));
  }
  function sampleSpark(key, value) {
    const line = $(`#s-${key} polyline`);
    const history = st.hist[key], previousTop = sparkMax(key, history);
    const points = [...history, value], scroll = points.length > SPARK_SIZE;
    history.push(value);
    if (scroll) history.shift();
    const top = sparkMax(key, history);
    sparkMotion.get(key)?.();
    if (history.length < 2) return drawSpark(line, history, top);
    sparkMotion.set(key, animateReading(280, (t) => {
      if (t === 1) drawSpark(line, history, top);
      else drawSpark(line, points, previousTop + (top - previousTop) * t, scroll ? -t : 0, scroll ? 1 : t);
    }));
  }
  async function pullLive() {
    if (document.hidden) return;                       // janela minimizada ou coberta: não gasta CPU desenhando o que ninguém vê
    const mount = $("#l-cpu");
    let d;
    try { d = await api.live(); } catch (e) { return; }  // roda a cada 2 s: uma falha não pode virar erro solto
    if (!d || !d.drives || !mount || $("#l-cpu") !== mount) return;
    sampleSpark("cpu", d.cpu); sampleSpark("ram", d.ram_pct);
    const c = d.drives.find((x) => /^C/i.test(x.root)) || d.drives[0];
    let rate = null;
    if (d.disk_io !== null && d.disk_io !== undefined) {
      if (st.lastIo) rate = Math.max(0, (d.disk_io - st.lastIo.io) / Math.max(0.5, d.t - st.lastIo.t));
      st.lastIo = { io: d.disk_io, t: d.t };
    }
    if (rate !== null) sampleSpark("disk", rate);
    $("#l-cpu").textContent = Math.round(d.cpu) + "%";
    $("#l-ram").textContent = Math.round(d.ram_pct) + "%";
    $("#l-ram-s").textContent = `${fmt(d.ram_used)} de ${fmt(d.ram_total)}`;
    if (c) {
      const pct = (c.used / c.total) * 100;
      $("#l-disk").textContent = Math.round(pct) + "%";
      $("#l-disk").classList.toggle("hot", pct > 90);
      $("#l-disk-s").textContent = `${fmt(c.free)} livres em ${c.root.replace(/\\$/, "")}${rate !== null ? ` · ${fmt(rate)}/s agora` : ""}`;
    }
  }
  async function pullPing() {
    if (st.pinging || document.hidden) return;
    st.pinging = true;
    let ms = null;
    try { ms = await api.ping(); } catch (e) { ms = null; } finally { st.pinging = false; }   // um erro não pode travar o ping para sempre
    if (!$("#l-ping")) return;
    if (ms === null || ms === undefined) { $("#l-ping").textContent = "sem rede"; $("#l-ping-s").textContent = "Não consegui falar com a internet."; return; }
    sampleSpark("ping", ms);
    $("#l-ping").textContent = ms + " ms";
    $("#l-ping").classList.toggle("warn", ms > 100);
    $("#l-ping-s").textContent = ms > 100 ? "Alto para jogo online." : "Até a internet (1.1.1.1).";
  }

  function paintSpecs() {
    const box = $("#specs");
    if (!box || !st.specs) return;
    box.innerHTML = st.specs.cards.length ? st.specs.cards.map((c) => `<div class="card spec"><div style="min-width:0"><div class="k">${esc(c.k)}</div>
      <div class="v" title="${esc(c.v)}">${esc(c.v)}</div>${c.s ? `<div class="s">${esc(c.s)}</div>` : ""}</div></div>`).join("") : '<div class="muted">Não consegui ler as especificações.</div>';
  }
  on("specs", (d) => { st.specs = d; paintSpecs(); });

  const lv = (id, label, sub) => `<div class="card lv"><div class="k">${label}</div><b id="l-${id}">…</b><div class="s" id="l-${id}-s">${sub}</div>
    <svg class="spark" id="s-${id}" viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true"><polyline/></svg></div>`;

  return {
    mount(el) {
      el.innerHTML = head("Ao vivo", "Como o PC está agora e o que tem dentro dele.") + `<div class="scroll">
        <div class="live4">${lv("cpu", "Processador", "Uso agora")}${lv("ram", "Memória", "")}${lv("disk", "Disco do sistema", "")}${lv("ping", "Ping", "Medindo…")}</div>
        <h2>Ficha técnica</h2>
        <div class="specs" id="specs"><div class="muted">Lendo as especificações… (leva alguns segundos)</div></div></div>`;
      for (const [key, values] of Object.entries(st.hist)) drawSpark($(`#s-${key} polyline`), values, sparkMax(key, values));
    },
    show() {
      pullLive();
      st.timer = setInterval(pullLive, 2000);
      st.later = [later(() => { pullPing(); st.ptimer = setInterval(pullPing, 4000); }, SETTLE + 700)];
      if (st.specs) paintSpecs(); else st.later.push(later(() => api.specs(), SETTLE + 1200));
    },
    unmount() {
      clearInterval(st.timer); clearInterval(st.ptimer);
      st.later.forEach((cancel) => cancel()); st.later = [];
      for (const cancel of sparkMotion.values()) cancel();
      sparkMotion.clear();
    },
  };
})();

// ============================================================ ESPAÇO / ARQUIVOS GRANDES
SpaceTabs.files = (() => {
  const F = { rows: [], level: "", query: "", checked: new Set(), scanning: false, progress: "", min: 100, root: "C:\\", sel: -1 };
  const TABS = [["dirs", "Pastas"], ["files", "Arquivos grandes"], ["dups", "Duplicados"], ["dl", "Downloads antigos"]];
  const W = workWait({ id: "bfwait", title: "Procurando arquivos grandes", rows: 7,
    sub: "Percorro o disco inteiro e guardo só os maiores. Só listo: nada é apagado agora.",
    steps: [["walk", "Percorrendo as pastas do disco"], ["risk", "Avaliando o risco de cada arquivo"]] });

  const visible = () => {
    const q = F.query.toLowerCase();
    return F.rows.filter((r) => (!F.level || r.level === F.level) && (!q || r.path.toLowerCase().includes(q)));
  };
  const safeRows = () => F.rows.filter((r) => r.level === "ok");

  function renderList() {
    const box = $("#list");
    if (!box) return;
    const rows = visible();
    if (F.scanning) W.put(box);
    else if (!F.rows.length) box.innerHTML = '<div class="empty">Escolha o disco e o tamanho mínimo e clique em “Procurar”.</div>';
    else if (!rows.length) box.innerHTML = '<div class="empty">Nada aqui. </div>';
    else box.innerHTML = rows.map((r) => {
      const name = r.path.split("\\").pop(), folder = r.path.slice(0, r.path.lastIndexOf("\\"));
      const lock = r.level === "danger";
      return `<div class="row ${F.sel === r.id ? "sel" : ""}" data-id="${r.id}">
        <div class="cb ${F.checked.has(r.id) ? "on" : ""}" data-a="check" title="Marcar"></div>
        <div><span class="pill ${r.level}">${esc(r.label)}</span></div>
        <div style="min-width:0"><div class="name">${esc(name)}</div><div class="why" title="${esc(r.path)}">${esc(folder)} • ${esc(r.reason)}</div></div>
        <div class="size">${fmt(r.size)}</div>
        <div class="acts"><button class="mini" data-a="show">Mostrar</button>
          <button class="mini red" data-a="trash" ${lock ? 'disabled title="Protegido: pode quebrar o Windows ou um programa"' : 'title="Mandar para a lixeira"'}>${lock ? "Protegido" : "Lixeira"}</button></div></div>`;
    }).join("");
    const safe = safeRows(), total = safe.reduce((a, r) => a + r.size, 0);
    const sb = $("#delsafe");
    sb.disabled = !safe.length || F.scanning;
    sb.textContent = safe.length ? `Apagar todos os seguros (${fmt(total)})` : "Apagar todos os seguros";
    const chk = [...F.checked].map((id) => F.rows.find((r) => r.id === id)).filter(Boolean);
    const cb = $("#delchk");
    cb.hidden = !chk.length;
    cb.textContent = `Lixeira nos ${chk.length} marcados (${fmt(chk.reduce((a, r) => a + r.size, 0))})`;
    $("#count").textContent = F.scanning ? "" : `${rows.length} de ${F.rows.length} arquivos • ${chk.length} marcados`;
    $("#scan").disabled = F.scanning;
    $("#scan").textContent = F.scanning ? "Procurando…" : "Procurar";
  }

  async function trash(rows, what) {
    const locked = rows.filter((r) => r.level === "danger");
    if (locked.length) { toast("Tem arquivo protegido na seleção. Tire da seleção."); return; }
    const total = rows.reduce((a, r) => a + r.size, 0);
    const detail = rows.length === 1 ? `${rows[0].label}: ${rows[0].reason}\n\n${rows[0].path}` : `${rows.length} arquivos (${fmt(total)}).`;
    const ok = await confirmBox({ title: what, ok: "Mandar para a lixeira", danger: rows.some((r) => r.level === "care"),
      body: detail + "\n\nDá pra recuperar da lixeira do Windows." });
    if (!ok) return;
    busy(1);
    const res = await api.trash(rows.map((r) => r.path));
    busy(-1);
    const gone = new Set(res.done);
    F.rows = F.rows.filter((r) => !gone.has(r.path));
    F.checked = new Set([...F.checked].filter((id) => F.rows.some((r) => r.id === id)));
    renderList();
    toast(res.failed.length ? `${res.done.length} ok, ${res.failed.length} falharam: ${res.failed[0].err}` : `${fmt(res.freed)} na lixeira`);
    api.info().then((i) => (window.INFO = i));
  }

  on("scan:progress", (d) => {
    if (d.n < 0) W.step("risk");
    else W.set({ note: d.dir ? pathTail(d.dir) : "", count: `${nBR(d.n)} arquivos vistos` });
  });
  on("scan:done", (rows) => { F.rows = rows; F.checked.clear(); F.scanning = false; F.sel = -1; busy(-1); W.stop(); renderList(); revealList($("#list")); });

  return {
    mount(el) {
      el.innerHTML = `
        <div class="card bar2">
          <div class="fld"><label for="root">Onde procurar</label>
            <select id="root">${((window.INFO && window.INFO.drives) || ["C:\\"]).map((d) => `<option ${d === F.root ? "selected" : ""}>${esc(d)}</option>`).join("")}</select></div>
          <div class="fld"><label for="min">Tamanho mínimo</label>
            <select id="min">${[50, 100, 500, 1024].map((m) => `<option value="${m}" ${m === F.min ? "selected" : ""}>maiores que ${m >= 1024 ? "1 GB" : m + " MB"}</option>`).join("")}</select></div>
          <button class="btn" id="scan">Procurar</button>
          <div class="fld grow"><label for="q">Filtrar resultados</label>
            <input class="search" id="q" placeholder="Nome ou pasta…" value="${esc(F.query)}"></div>
        </div>
        <div class="filters">
          ${[["", "Todos"], ["ok", "Seguros"], ["care", "Cuidado"], ["danger", "Perigo"]].map(([l, t]) => `<button class="chip ${F.level === l ? "on" : ""}" data-l="${l}">${t}</button>`).join("")}
          <span style="flex:1"></span>
          <button class="btn red" id="delchk" hidden></button>
          <button class="btn" id="delsafe" disabled>Apagar todos os seguros</button>
        </div>
        <div class="muted legend">SEGURO = o programa recria • CUIDADO = só você sabe • NÃO APAGUE = pode quebrar o Windows</div>
        <div class="card" style="flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden">
          <div class="head"><span></span><span>Risco</span><span>Arquivo</span><span style="text-align:right">Tamanho</span><span></span></div>
          <div class="list" id="list"></div>
        </div>
        <div class="muted" id="count"></div>`;
      $("#scan").onclick = () => {
        F.scanning = true; F.progress = "Procurando…"; F.rows = []; F.checked.clear(); W.start();
        F.root = $("#root").value; F.min = +$("#min").value;
        busy(1); renderList();
        api.scan_files(F.root, F.min);
      };
      $("#q").oninput = (e) => { F.query = e.target.value; renderList(); };
      $$("[data-l]", el).forEach((c) => c.onclick = () => { F.level = c.dataset.l; $$("[data-l]", el).forEach((x) => x.classList.toggle("on", x === c)); renderList(); });
      $("#delsafe").onclick = () => trash(safeRows(), "Apagar todos os seguros");
      $("#delchk").onclick = () => trash([...F.checked].map((id) => F.rows.find((r) => r.id === id)).filter(Boolean), "Mandar marcados para a lixeira");
      $("#list").onclick = (e) => {
        const row = e.target.closest(".row");
        if (!row) return;
        const r = F.rows.find((x) => x.id === +row.dataset.id), a = e.target.dataset.a;
        if (a === "check") { F.checked.has(r.id) ? F.checked.delete(r.id) : F.checked.add(r.id); renderList(); }
        else if (a === "show") api.reveal(r.path);
        else if (a === "trash") trash([r], "Mandar para a lixeira");
        else { F.sel = r.id; $$(".row").forEach((x) => x.classList.toggle("sel", +x.dataset.id === r.id)); }
      };
      renderList();
    },
    info() { const s = $("#root"); if (s && window.INFO) s.innerHTML = window.INFO.drives.map((d) => `<option ${d === F.root ? "selected" : ""}>${esc(d)}</option>`).join(""); },
  };
})();

// ============================================================================ AJUSTES
Pages.settings = {
  mount(el) {
    const accents = ["#c6f24e", "#3ddc97", "#4fd1e6", "#5b9dff", "#f2c94c", "#ff8a3d", "#ef5d8f", "#e9eaed"];
    el.innerHTML = `
      <div><h1>Configurações</h1><div class="muted">Atualizações, proteção, aparência e segundo plano. Tudo muda na hora e fica salvo.</div></div>
      <div class="scroll"><div class="tw-wrap">
        <section class="tw-grp"><div class="tw-lab"><b>Atualizações</b><div class="cnt">Você está na <strong>v${esc((window.INFO || {}).version || "")}</strong></div>
          <div class="sum">O WebDark confere sozinho a cada 6 horas.</div></div>
          <div class="panel tw-list"><div class="tw-row"><div><div class="nm">Procurar versão nova</div>
            <div class="ds">Quando tem versão nova, aparece uma faixa no topo e um botão na lateral.</div></div>
            <button class="ghost sm" id="updcheck">Procurar agora</button></div></div></section>
        <section class="tw-grp"><div class="tw-lab"><b>Proteção</b><div class="sum">Para voltar atrás se um ajuste der problema.</div></div>
          <div class="panel tw-list"><div class="tw-row"><div><div class="nm">Ponto de restauração</div>
            <div class="ds">Uma cópia das configurações do Windows para voltar se algo der errado. O WebDark já cria um sozinho antes do primeiro ajuste de sistema. Precisa de administrador.</div></div>
            <button class="ghost sm" id="restore">Criar agora</button></div></div></section>
        <section class="tw-grp"><div class="tw-lab"><b>Problemas</b><div class="sum">Algo quebrou? Mande para a gente arrumar.</div></div>
          <div class="panel tw-list"><div class="tw-row"><div><div class="nm">Reportar um bug</div>
            <div class="ds">Junta os registros de erro num arquivo .zip na Área de Trabalho, para você mandar num ticket no Discord.</div></div>
            <button class="ghost sm" id="bugrep">Reportar bug</button></div></div></section>
        <section class="tw-grp"><div class="tw-lab"><b>Aparência</b><div class="sum">A cor de destaque tinge a interface toda: fundos, menu, botões, abas e barras.</div></div>
          <div class="panel tw-list">
            <div class="tw-row"><div><div class="nm">Cor de destaque</div><div class="ds">Escolha uma ou use o seletor para qualquer cor.</div>
              <div class="swatches" style="margin-top:12px" id="sw">${accents.map((c) => `<i style="background:${c}" data-c="${c}" title="${c}"></i>`).join("")}
                <input type="color" id="custom" title="Outra cor"></div></div></div>
            <div class="tw-row"><div><div class="nm">Fonte</div><div class="ds">A fonte de todas as telas.</div></div>
              <select id="font"><option>Segoe UI</option><option>Georgia</option><option>Consolas</option><option>Arial</option></select></div>
            <div class="tw-row"><div><div class="nm">Voltar ao padrão</div><div class="ds">Cor verde-limão e Segoe UI.</div></div>
              <button class="ghost sm" id="reset">Voltar ao padrão</button></div>
          </div></section>
      </div></div>`;
    const sync = () => {
      $$("#sw i").forEach((i) => i.classList.toggle("on", i.dataset.c.toLowerCase() === theme.accent.toLowerCase()));
      $("#custom").value = theme.accent;
      $("#font").value = theme.font;
    };
    const change = (patch) => { applyTheme({ ...theme, ...patch }); saveTheme(); sync(); };
    $("#sw").onclick = (e) => { if (e.target.dataset.c) change({ accent: e.target.dataset.c }); };
    $("#custom").oninput = (e) => change({ accent: e.target.value });
    $("#font").onchange = (e) => change({ font: e.target.value });
    $("#reset").onclick = () => change({ ...THEME_DEFAULT });
    $("#restore").onclick = async () => {
      if (needAdmin()) return;
      const b = $("#restore"); b.disabled = true; b.textContent = "Criando…"; busy(1);
      const r = await api.restore_point();
      busy(-1); b.disabled = false; b.textContent = "Criar agora"; toast(r.msg);
    };
    $("#bugrep").onclick = async () => {
      const go1 = await confirmBox({ title: "Criar o relatório de bug?",
        body: "O arquivo leva: versão do WebDark e do Windows, processador, placa de vídeo, RAM, registros de erro e os ajustes do WebDark e da dock. Seu nome de usuário e o nome do PC são tirados dos caminhos. Nada é enviado sozinho.",
        ok: "Criar arquivo" });
      if (!go1) return;
      const b = $("#bugrep"); b.disabled = true; b.textContent = "Juntando…"; busy(1);
      let r = null;
      try { r = await api.bug_report(); } catch (e) { r = { ok: false, msg: "Não consegui falar com o programa." }; }
      busy(-1); b.disabled = false; b.textContent = "Reportar bug";
      if (!r.ok) return toast(r.msg);
      const go2 = await confirmBox({ title: "Arquivo pronto",
        body: `${r.name} está na Área de Trabalho.\n\n1. Entre no nosso Discord.\n2. Abra um ticket.\n3. Arraste o arquivo para lá e conte o que aconteceu.`,
        ok: "Abrir o Discord", cancel: "Fechar" });
      if (go2) api.bug_discord();
    };
    $("#updcheck").onclick = async () => {
      const b = $("#updcheck"); b.disabled = true; b.textContent = "Procurando…";
      const r = await api.update_check_now();
      b.disabled = false; b.textContent = "Procurar agora";
      toast(r.found ? `Versão ${r.version} disponível! Veja a faixa no topo.` : "Você já está na versão mais nova.");
      if (r.found) UPD_HIDDEN = false, updBanner();
    };
    sync();
  },
};
