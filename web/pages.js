// Telas: Início, Espaço > Arquivos grandes, Ajustes. As outras ficam em pages2.js e pages3.js.
const SpaceTabs = {};

Pages._soon = (id) => ({
  mount(el) {
    const [, label] = NAV_ITEMS.find((n) => n[0] === id);
    el.innerHTML = `<div class="soon-card card">${ICON(id, "ico big")}<h1 style="margin:8px 0">${label}</h1>
      <p class="muted">Esta tela está sendo feita e chega numa das próximas versões.</p></div>`;
  },
});

// ================================================================== INÍCIO
// Nota 0-100 por área (quanto dos ajustes recomendados já está ligado), radar do perfil, "Otimizar tudo",
// ações rápidas e quatro leituras ao vivo (CPU, memória, disco, ping). A nota usa o estado das telas de ajustes (TW).
Pages.home = (() => {
  const st = { sum: null, pct: 0, text: "", cleaning: false, loadedAt: 0, loading: false, opt: null, optRes: null, watching: false,
    hist: { cpu: [], ram: [], disk: [], ping: [] }, lastIo: null, pinging: false };
  const sparkMotion = new Map();
  // área: id da tela de ajustes, nome, para onde o clique leva
  const AREAS = [["fps", "FPS", ["fps", "fpsadj"]], ["input", "Input Lag", ["input"]], ["system", "Sistema", ["system", "sysadj"]],
    ["mem", "Memória", ["mem", "memadj"]], ["net", "Rede", ["net", "netadj"]], ["storage", "Armazenamento", ["storage"]], ["privacy", "Privacidade", ["privacy"]]];
  // Peso na nota: sem risco conta inteiro, risco médio conta metade, risco alto não conta (a nota nunca empurra você para ele).
  const W = { "": 1, medio: 0.5, alto: 0 };

  const ready = () => TW.state.user !== null && TW.state.sys !== null;
  function scores() {
    return AREAS.map(([id, name, to]) => {
      let w = 0, g = 0;
      TW.items(id).filter((t) => t.available).forEach((t) => { const k = W[t.risk || ""] ?? 0; w += k; if (t.on) g += k; });
      return { id, name, to, score: w ? Math.round((g / w) * 100) : null };
    });
  }
  // o que o "Otimizar tudo" ligaria agora (mesma regra do Python: sem risco, existe no PC, desligado)
  const pending = () => AREAS.flatMap(([id]) => TW.items(id)).filter((t) => !t.risk && t.auto !== false && t.available && !t.on);

  // ---- radar: um eixo por área, anéis de 25 em 25
  function radar(sc, scanning = false) {
    const N = sc.length, cx = 150, cy = 128, R = 92;
    const pt = (i, v) => { const a = -Math.PI / 2 + (i * 2 * Math.PI) / N; return [cx + Math.cos(a) * R * v, cy + Math.sin(a) * R * v]; };
    const ring = (v) => sc.map((_, i) => pt(i, v).map((n) => n.toFixed(1)).join(",")).join(" ");
    const weak = sc.filter((s) => s.score !== null).sort((a, b) => a.score - b.score)[0];
    const poly = sc.map((s, i) => pt(i, Math.max(0.04, (s.score || 0) / 100)).map((n) => n.toFixed(1)).join(",")).join(" ");
    const labels = sc.map((s, i) => {
      const [x, y] = pt(i, 1.2), anchor = Math.abs(x - cx) < 6 ? "middle" : x > cx ? "start" : "end";
      return `<text x="${x.toFixed(1)}" y="${(y + 4).toFixed(1)}" text-anchor="${anchor}" class="${s === weak ? "weak" : ""}">${esc(s.name)}</text>`;
    }).join("");
    const dots = sc.map((s, i) => { const [x, y] = pt(i, Math.max(0.04, (s.score || 0) / 100)); return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${s === weak ? 4 : 2.5}" class="${s === weak ? "weak" : ""}"/>`; }).join("");
    return `<svg viewBox="-56 0 412 256" ${scanning ? 'aria-hidden="true"' : 'role="img" aria-label="Nota por área"'}>
      ${[0.25, 0.5, 0.75, 1].map((v) => `<polygon class="ring" points="${ring(v)}"/>`).join("")}
      ${sc.map((_, i) => { const [x, y] = pt(i, 1); return `<line class="axis" x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}"/>`; }).join("")}
      ${scanning ? "" : `<polygon class="area" points="${poly}"/>${dots}`}${labels}</svg>`;
  }

  function paintScore() {
    const box = $("#h-score");
    if (!box) return;
    const loading = !ready();
    const scanRadar = $("#h-scan-radar"), result = $("#h-radar");
    const revealing = !loading && result.hidden && !scanRadar.hidden;
    $("#h-scan").hidden = !loading;
    result.hidden = loading;
    box.parentElement.hidden = loading;
    $("#h-weak").hidden = loading;
    if (loading) {
      scanRadar.hidden = false;
      for (const key of ["user", "sys"]) {
        const status = $("#h-scan-" + key);
        const done = TW.state[key] !== null;
        const message = done ? "Concluída" : "Verificando";
        status.parentElement.classList.toggle("done", done);
        if (status.textContent !== message) status.textContent = message;
      }
      return;
    }
    if (revealing && !reducedMotion.matches) {
      result.classList.add("reveal");
      const fade = scanRadar.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 380, easing: motionEase });
      fade.onfinish = () => { scanRadar.hidden = true; result.classList.remove("reveal"); };
    } else if (reducedMotion.matches || !scanRadar.getAnimations().length) scanRadar.hidden = true;
    const sc = scores(), valid = sc.filter((s) => s.score !== null);
    const total = valid.length ? Math.round(valid.reduce((a, s) => a + s.score, 0) / valid.length) : 0;
    const weak = [...valid].sort((a, b) => a.score - b.score)[0];
    box.textContent = valid.length ? total : "–";
    $("#h-weak").innerHTML = !valid.length ? "Não achei ajustes para medir neste PC."
      : weak && weak.score < 100
      ? `Ponto mais fraco: <button class="link" data-go="${weak.to.join("/")}">${esc(weak.name)}</button>, com ${weak.score}.`
      : "Todos os ajustes recomendados estão ligados.";
    $("#h-areas").innerHTML = sc.map((s) => `<button class="area-row ${s === weak && s.score < 100 ? "weak" : ""}" data-go="${s.to.join("/")}">
      <span>${esc(s.name)}</span><div class="meter"><i style="width:${s.score || 0}%"></i></div><b>${s.score === null ? "–" : s.score}</b></button>`).join("");
    const chart = radar(sc);
    if (result.dataset.chart !== chart) {
      result.dataset.chart = chart;
      result.innerHTML = chart;
    }
    paintOpt();
  }

  // ---- Otimizar tudo
  function paintProgress(bar, value) {
    const pct = Math.max(0, Math.min(100, value));
    $("i", bar).style.width = pct + "%";
    bar.setAttribute("aria-valuenow", Math.round(pct));
  }
  function paintOpt() {
    const btn = $("#h-opt");
    if (!btn) return;
    const txt = $("#h-opt-txt"), bar = $("#h-opt-bar");
    if (st.opt) {
      btn.disabled = true; btn.textContent = "Otimizando…";
      bar.hidden = false;
      paintProgress(bar, st.opt.n ? (st.opt.i / st.opt.n) * 100 : 0);
      txt.textContent = st.opt.i ? `${st.opt.i} de ${st.opt.n}: ${st.opt.name}` : st.opt.name;
      return;
    }
    bar.hidden = true;
    btn.textContent = "Otimizar tudo";
    if (!ready()) { btn.disabled = true; txt.textContent = ""; return; }
    const p = pending(), admin = isAdminNow(), mine = p.filter((t) => t.kind === "user");
    btn.disabled = !p.length;
    if (st.optRes) {
      const r = st.optRes;
      txt.innerHTML = `Pronto: ${r.applied.length} ${r.applied.length === 1 ? "ajuste ligado" : "ajustes ligados"}.${r.reboot ? " Reinicie o PC para alguns valerem." : ""}`
        + (r.failed.length ? ` <button class="link" id="h-fail">${r.failed.length} não ${r.failed.length === 1 ? "deu" : "deram"} certo</button>` : "");
      const f = $("#h-fail");
      if (f) f.onclick = () => confirmBox({ title: "O que não deu certo", ok: "Fechar", cancel: "Voltar",
        bodyHtml: r.failed.map((x) => `<p><b class="h">${esc(x.name)}</b>${esc(x.msg || "Sem detalhe.")}</p>`).join("") });
      return;
    }
    txt.textContent = !p.length ? "Tudo o que não tem risco já está ligado."
      : admin || mine.length === p.length ? `Liga ${p.length} ${p.length === 1 ? "ajuste" : "ajustes"} sem risco. Risco médio e alto ficam de fora.`
      : `Liga ${p.length} ajustes sem risco (${p.length - mine.length} precisam de administrador).`;
  }

  async function optimize() {
    const p = pending(), admin = isAdminNow(), mine = p.filter((t) => t.kind === "user");
    let list = p;
    if (!admin && mine.length < p.length) {
      const c = await choiceBox({ title: "Otimizar tudo", body: `${p.length - mine.length} dos ${p.length} ajustes sem risco mexem no sistema e precisam de administrador.`,
        options: [{ id: "admin", label: "Reabrir como administrador", hint: `Recomendado: liga todos os ${p.length}.`, primary: true }]
          .concat(mine.length ? [{ id: "user", label: `Ligar só ${mine.length === 1 ? "o 1" : "os " + mine.length} do seu usuário`, hint: "Não precisam de administrador." }] : []) });
      if (!c) return;
      if (c === "admin") return $("#adminBtn").click();
      list = mine;
    }
    const by = AREAS.map(([id, name]) => [name, list.filter((t) => t.screen === id).length]).filter(([, n]) => n);
    const boot = list.filter((t) => t.reboot).length, sys = list.some((t) => t.kind === "sys");
    const body = `<p>Vou ligar <b>${list.length} ${list.length === 1 ? "ajuste" : "ajustes"} sem risco</b>, um por um:</p>
      <p>${by.map(([n, k]) => `${esc(n)} ${k}`).join(" · ")}</p>
      <p>Ajustes de risco médio ou alto não entram.${sys ? " Antes, crio um ponto de restauração." : ""}${boot ? ` ${boot} ${boot === 1 ? "pede" : "pedem"} reiniciar o PC.` : ""}
      Dá para desfazer cada um no botão dele, na tela de cada ajuste.</p>`.replace(/\s*\n\s*/g, " ");
    if (!await confirmBox({ title: "Otimizar tudo", bodyHtml: body, ok: "Otimizar" })) return;
    st.optRes = null; st.opt = { i: 0, n: list.length, name: "Começando…" }; busy(1); paintOpt();
    let started = false;
    try { started = await api.optimize_all(); } catch (e) { started = null; }      // null: o Python deu erro ao começar
    if (!started) { st.opt = null; busy(-1); toast(started === null ? "Não consegui começar. Tente de novo." : "Já tem uma otimização rodando."); paintOpt(); }
  }
  // erro no Python no meio do trabalho (evento "error", o core.js já mostra o aviso): opt:done e clean:done não vêm mais,
  // então solta os botões em vez de deixar "Otimizando…" ou a faxina presos para sempre
  on("error", () => {
    if (st.opt) { st.opt = null; busy(-1); TW.load(true); paintOpt(); }
    if (st.cleaning) { st.cleaning = false; busy(-1); st.text = "A faxina parou no meio. Tente de novo."; st.loadedAt = 0; paintQuick(); }
  });
  on("opt:progress", (d) => { st.opt = d; paintOpt(); });
  on("opt:done", (d) => {
    st.opt = null; st.optRes = d; busy(-1);
    toast(`${d.applied.length} ${d.applied.length === 1 ? "ajuste ligado" : "ajustes ligados"}.${d.note ? " " + d.note : ""}`);
    TW.load(true);
    paintOpt();
  });

  // ---- ações rápidas e faxina
  function paintQuick() {
    const s = st.sum || {};
    const c = $("#q-clean");
    if (!c) return;
    const done = !!st.loadedAt;                         // o resumo terminou: o que não veio não vem mais (não fica "Medindo…" para sempre)
    c.textContent = st.cleaning || st.text ? st.text
      : s.junk != null ? `Temporários, cache e lixeira. Dá para limpar ${fmt(s.junk)}.` : `Temporários, cache e lixeira.${done ? "" : " Medindo…"}`;
    $("#q-start").textContent = s.startup != null ? `${s.startup} ${s.startup === 1 ? "programa abre" : "programas abrem"} junto com o PC.`
      : done ? "Veja e escolha o que liga com o Windows." : "Lendo…";
    $("#go").disabled = st.cleaning;
    $("#q-bar").hidden = !st.cleaning;
    paintProgress($("#q-bar"), st.pct);
  }
  function load() {
    if (st.loading) return;
    st.loading = true;
    api.summary();
  }
  on("summary", (d) => {
    st.sum = { ...(st.sum || {}), ...d };
    if (d.done) { st.loading = false; st.loadedAt = Date.now(); }
    paintQuick();
  });
  on("clean:step", (d) => { st.pct = Math.round((d.i / d.n) * 100); st.text = `Limpando: ${d.name} (${st.pct}%)`; paintQuick(); });
  on("clean:done", (d) => {
    st.cleaning = false; st.pct = 100; busy(-1);
    st.text = `Pronto: ${fmt(d.freed)} liberados.`;
    toast(fmt(d.freed) + " liberados");
    st.loadedAt = 0;
    paintQuick();
    load();
    api.info().then((i) => (window.INFO = i));
  });
  async function quickClean() {
    const ok = await confirmBox({ title: "Faxina rápida", ok: "Limpar agora",
      body: "Vou limpar arquivos temporários, cache dos navegadores, lixeira e restos de atualização.\n\nFeche os navegadores antes para limpar mais. Seus documentos, fotos e senhas não são tocados." });
    if (!ok) return;
    st.cleaning = true; st.pct = 0; st.text = "Começando…"; busy(1); paintQuick();
    api.quick_clean();
  }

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
    const d = await api.live().catch(() => null);      // um erro do Python não pode virar erro solto a cada 2 s
    if (!d || !mount || $("#l-cpu") !== mount) return;
    sampleSpark("cpu", d.cpu); sampleSpark("ram", d.ram_pct);
    const c = (d.drives || []).find((x) => /^C/i.test(x.root)) || (d.drives || [])[0];
    let rate = null;
    if (d.disk_io !== null && d.disk_io !== undefined) {
      if (st.lastIo) rate = Math.max(0, (d.disk_io - st.lastIo.io) / Math.max(0.5, d.t - st.lastIo.t));
      st.lastIo = { io: d.disk_io, t: d.t };
    }
    if (rate !== null) sampleSpark("disk", rate);
    $("#l-cpu").textContent = Math.round(d.cpu) + "%";
    $("#l-ram").textContent = Math.round(d.ram_pct) + "%";
    $("#l-ram-s").textContent = `${fmt(d.ram_used)} de ${fmt(d.ram_total)}`;
    if (c && c.total) {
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
  const qa = (q, title, subId, sub) => `<button class="qa-row" data-q="${q}" ${q === "clean" ? 'id="go"' : ""}><div><b>${title}</b><div class="muted" ${subId ? `id="${subId}"` : ""}>${sub}</div>
    ${q === "clean" ? '<div class="bar" id="q-bar" role="progressbar" aria-label="Faxina rápida" hidden><i></i></div>' : ""}</div>${ICON("chev")}</button>`;

  return {
    mount(el) {
      el.innerHTML = `
        <div><h1>Início</h1><div class="muted">Como o seu PC está para jogos agora, e o que dá para melhorar sem risco.</div></div>
        <div class="scroll">
          <div class="home">
            <section class="panel score">
              <div class="sc-main">
                <div class="sc-k">Nota de otimização</div>
                <div class="sc-scan" id="h-scan">
                  <strong>Verificando o PC</strong>
                  <ul class="sc-checks" aria-live="polite">
                    <li><span>Preferências do usuário</span><span id="h-scan-user"></span></li>
                    <li><span>Ajustes do Windows</span><span id="h-scan-sys"></span></li>
                  </ul>
                </div>
                <div class="sc-n" hidden><strong id="h-score"></strong><span>de 100</span></div>
                <div class="sc-why" id="h-weak" hidden></div>
                <div class="sc-act"><button class="btn" id="h-opt" disabled>Otimizar tudo</button><div class="muted" id="h-opt-txt"></div></div>
                <div class="bar" id="h-opt-bar" role="progressbar" aria-label="Otimização" hidden><i></i></div>
              </div>
              <div class="sc-radar" id="h-radar" hidden></div>
              <div class="sc-radar sc-scan-radar" id="h-scan-radar" aria-hidden="true" ${ready() ? "hidden" : ""}>
                ${radar(AREAS.map(([id, name, to]) => ({ id, name, to, score: null })), true)}
                <div class="sc-scan-circle">
                  <div class="sc-scan-beam"></div>
                  <i></i><i></i><i></i>
                </div>
              </div>
              <div class="areas" id="h-areas"></div>
              <div class="sc-foot">A nota é quanto dos ajustes recomendados de cada área já está ligado. Risco médio conta metade; risco alto não conta.</div>
            </section>
            <section class="panel quick">
              <div class="ph"><b>Ações rápidas</b></div>
              ${qa("clean", "Faxina rápida", "q-clean", "")}
              ${qa("start", "O que abre com o Windows", "q-start", "Lendo…")}
              ${qa("dns", "Achar o DNS mais rápido", "", "Testa servidores conhecidos e mostra o melhor para você.")}
              ${qa("game", "Verificar os jogos", "", "Confere o que tira FPS nos jogos instalados.")}
            </section>
          </div>
          <div class="live4">
            ${lv("cpu", "Processador", "Uso agora")}
            ${lv("ram", "Memória", "")}
            ${lv("disk", "Disco do sistema", "")}
            ${lv("ping", "Ping", "Medindo…")}
          </div>
          <h2>Ficha técnica</h2>
          <div class="specs" id="specs"><div class="muted">Lendo as especificações… (leva alguns segundos)</div></div>
        </div>`;
      const goTo = (s) => { const [p, t] = s.split("/"); go(p, t); };
      el.onclick = (e) => {
        const g = e.target.closest("[data-go]");
        if (g) return goTo(g.dataset.go);
        const q = e.target.closest("[data-q]");
        if (!q) return;
        if (q.dataset.q === "clean") return !st.cleaning && quickClean();
        goTo({ start: "apps/start", dns: "net/net", game: Pages.game ? "fps/game" : "fps/fpsadj" }[q.dataset.q]);
      };
      $("#h-opt").onclick = optimize;
      if (!st.watching) { st.watching = true; TW.watch(paintScore); }
      paintScore(); paintQuick();
      for (const [key, values] of Object.entries(st.hist)) drawSpark($(`#s-${key} polyline`), values, sparkMax(key, values));
      // Abertura em escada: só o barato (CPU/memória) sai na hora. O resto espera a entrada da tela acabar e vai um por vez
      // (nota do PC, depois ping e faxina, por último a ficha técnica), para o Python não puxar tudo junto no 1º desenho.
      pullLive();
      st.timer = setInterval(pullLive, 2000);
      st.later = [
        later(() => { pullPing(); st.ptimer = setInterval(pullPing, 4000); }, SETTLE + 700),
      ];
      if (st.specs) paintSpecs(); else st.later.push(later(() => api.specs(), SETTLE + 2200));
    },
    show() {
      st.later.push(
        later(() => { if (!st.opt) TW.load(); }, SETTLE),
        later(() => { if (Date.now() - st.loadedAt > 60000) load(); }, SETTLE + 1300),
      );
    },
    unmount() {
      clearInterval(st.timer); clearInterval(st.ptimer);
      (st.later || []).forEach((cancel) => cancel()); st.later = [];
      for (const cancel of sparkMotion.values()) cancel();
      sparkMotion.clear();
    },
    info() { paintOpt(); },
  };
})();

// ============================================================ ESPAÇO / ARQUIVOS GRANDES
SpaceTabs.files = (() => {
  const F = { rows: [], level: "", query: "", checked: new Set(), scanning: false, progress: "", min: 100, root: "C:\\", sel: -1, done: "" };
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
    else if (!F.rows.length) box.innerHTML = F.done ? `<div class="empty">Nenhum arquivo ${esc(F.done)}. Tente um tamanho mínimo menor.</div>`
      : '<div class="empty">Escolha o disco e o tamanho mínimo e clique em “Procurar”.</div>';
    else if (!rows.length) box.innerHTML = '<div class="empty">Nenhum arquivo com esse filtro.</div>';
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
    sb.textContent = safe.length ? `Mandar os seguros pra lixeira (${fmt(total)})` : "Mandar os seguros pra lixeira";
    const chk = [...F.checked].map((id) => F.rows.find((r) => r.id === id)).filter(Boolean);
    const cb = $("#delchk");
    cb.hidden = !chk.length;
    cb.textContent = `${chk.length === 1 ? "Lixeira no 1 marcado" : `Lixeira nos ${chk.length} marcados`} (${fmt(chk.reduce((a, r) => a + r.size, 0))})`;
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
    let res = null;
    try { res = await api.trash(rows.map((r) => r.path)); } catch (e) { res = null; } finally { busy(-1); }
    if (!res || !Array.isArray(res.done)) { toast("Não consegui mandar para a lixeira. Tente de novo."); return; }
    res.failed = res.failed || [];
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
  on("scan:done", (rows) => {
    F.rows = Array.isArray(rows) ? rows : []; F.checked.clear(); F.scanning = false; F.sel = -1; busy(-1); W.stop(); renderList(); revealList($("#list"));
  });
  // erro no Python durante a busca: scan:done não vem mais; para a espera em vez de girar para sempre
  // ("error" não tem dono no OWNER: só desenha com esta aba aberta, senão pegava o #list de outra aba)
  on("error", () => { if (!F.scanning) return; F.scanning = false; F.done = ""; busy(-1); W.stop(); if (current === "files") renderList(); });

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
          ${[["", "Todos"], ["ok", "Seguros"], ["care", "Cuidado"], ["danger", "Não apague"]].map(([l, t]) => `<button class="chip ${F.level === l ? "on" : ""}" data-l="${l}">${t}</button>`).join("")}
          <span style="flex:1"></span>
          <button class="btn red" id="delchk" hidden></button>
          <button class="btn" id="delsafe" disabled>Mandar os seguros pra lixeira</button>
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
        F.done = `maior que ${F.min >= 1024 ? "1 GB" : F.min + " MB"} em ${F.root}`;
        busy(1); renderList();
        api.scan_files(F.root, F.min);
      };
      $("#q").oninput = (e) => { F.query = e.target.value; renderList(); };
      $$("[data-l]", el).forEach((c) => c.onclick = () => { F.level = c.dataset.l; $$("[data-l]", el).forEach((x) => x.classList.toggle("on", x === c)); renderList(); });
      $("#delsafe").onclick = () => trash(safeRows(), "Mandar os seguros pra lixeira");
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
    info() { const s = $("#root"); if (s && window.INFO && Array.isArray(window.INFO.drives)) s.innerHTML = window.INFO.drives.map((d) => `<option ${d === F.root ? "selected" : ""}>${esc(d)}</option>`).join(""); },
  };
})();

// ============================================================================ AJUSTES
Pages.settings = {
  mount(el) {
    const accents = ["#c6f24e", "#3ddc97", "#4fd1e6", "#5b9dff", "#f2c94c", "#ff8a3d", "#ef5d8f", "#e9eaed"];
    el.innerHTML = `
      <div><h1>Configurações</h1><div class="muted">Atualizações, proteção, aparência e segundo plano. Tudo muda na hora e fica salvo.</div></div>
      <div class="scroll"><div class="tw-wrap">
        <section class="tw-grp"><div class="tw-lab"><b>Atualizações</b><div class="cnt">Você está na <strong id="setver">v${esc((window.INFO || {}).version || "")}</strong></div>
          <div class="sum">O WebDark confere sozinho a cada 6 horas.</div></div>
          <div class="panel tw-list"><div class="tw-row"><div><div class="nm">Procurar versão nova</div>
            <div class="ds">Quando tem versão nova, aparece uma faixa no topo e um botão na lateral.</div></div>
            <button class="ghost sm" id="updcheck">Procurar agora</button></div></div></section>
        <section class="tw-grp"><div class="tw-lab"><b>Proteção</b><div class="sum">Para voltar atrás se um ajuste der problema.</div></div>
          <div class="panel tw-list"><div class="tw-row"><div><div class="nm">Ponto de restauração</div>
            <div class="ds">Uma cópia das configurações do Windows para voltar se algo der errado. O WebDark já cria um sozinho antes do primeiro ajuste de sistema. Precisa de administrador.</div></div>
            <button class="ghost sm" id="restore">Criar agora</button></div></div></section>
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
      toast("Criando o ponto de restauração. Pode levar alguns minutos.");
      let r = null;
      try { r = await api.restore_point(); } catch (e) { r = null; }
      finally { busy(-1); b.disabled = false; b.textContent = "Criar agora"; }       // o botão volta mesmo se o Python der erro
      toast((r && r.msg) || (r && r.ok ? "Ponto de restauração criado." : "Não consegui criar o ponto de restauração."));
    };
    $("#updcheck").onclick = async () => {
      const b = $("#updcheck"); b.disabled = true; b.textContent = "Procurando…";
      let r = null;
      try { r = await api.update_check_now(); } catch (e) { r = null; }
      finally { b.disabled = false; b.textContent = "Procurar agora"; }
      if (!r) return toast("Não consegui procurar agora. Confira a internet e tente de novo.");
      toast(r.found ? `Versão ${r.version} disponível! Veja a faixa no topo.` : "Você já está na versão mais nova.");
      if (r.found) UPD_HIDDEN = false, updBanner();
    };
    sync();
  },
  // a versão chega com o info() do Python; se a tela abriu antes, atualiza aqui
  info() { const v = $("#setver"); if (v && window.INFO) v.textContent = "v" + (window.INFO.version || ""); },
};
