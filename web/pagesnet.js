// Tela Rede, aba Conexão: uso da rede agora (gráfico e apps), Wi-Fi e adaptadores, melhor DNS, Otimização de Entrega,
// limite por programa, drivers e reparos.
Pages.netconn = (() => {
  const S = { scan: null, loading: false, loadAt: 0, dns: null, dnsBusy: false, dnsProg: "", apps: null, drivers: null, drvUpd: null, drvBusy: false, log: "", repairing: false };
  const alive = () => current === "net";
  const isAdmin = () => !!(window.INFO && window.INFO.admin);
  const ok = (r) => { if (r && r.ok === false) { toast("" + r.msg); return false; } return true; };
  const adminTag = () => (isAdmin() ? "" : ' <span class="tag q">Precisa de admin</span>');
  const card = (id, title, sub, body = "") => `<h2>${title}${sub ? ` <span class="muted" style="font-weight:400">${sub}</span>` : ""}</h2><div class="card" id="${id}" style="padding:14px 18px">${body}</div>`;

  // ------------------------------------------------------------ uso da rede agora
  // api.net_rate() a cada 1 s: bytes acumulados por placa + hora; a velocidade é a diferença entre duas leituras.
  // api.net_top(): apps que mais usam (bytes por app com administrador, senão conexões abertas). Só roda com a aba aberta.
  const SPAN = 60;                                  // segundos no gráfico
  const L = { timer: null, ro: null, prev: null, d: [], u: [], cur: null, tot: { d: 0, u: 0 }, peak: 0, top: null, topBusy: false, topAt: 0, rateBusy: false, rateAt: 0, rows: new Map(), rowsMode: "", hover: -1, hoverX: 0 };
  const dec = (v, d) => v.toFixed(d).replace(".", ",");
  function rateParts(n) {
    if (n === null || n === undefined) return ["…", ""];
    if (n < 1024) return [String(Math.round(n)), "B/s"];
    if (n < 1048576) { const v = n / 1024; return [dec(v, v < 10 ? 1 : 0), "KB/s"]; }
    if (n < 1073741824) { const v = n / 1048576; return [dec(v, v < 100 ? 1 : 0), "MB/s"]; }
    return [dec(n / 1073741824, 2), "GB/s"];
  }
  const rate = (n) => rateParts(n).join(" ");
  function bytesBR(n) {
    if (n < 1024) return Math.round(n) + " B";
    if (n < 1048576) { const v = n / 1024; return dec(v, v < 10 ? 1 : 0) + " KB"; }
    if (n < 1073741824) { const v = n / 1048576; return dec(v, v < 10 ? 1 : 0) + " MB"; }
    return dec(n / 1073741824, 2) + " GB";
  }
  // em bits, como os planos de internet são vendidos ("300 mega")
  const mbps = (n) => (n * 8 < 1e6 ? Math.round((n * 8) / 1000) + " kbps" : dec((n * 8) / 1e6, (n * 8) / 1e6 < 100 ? 1 : 0) + " Mbps");
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  function liveHtml() {
    const stat = (k, cls, label) => `<div class="nt-stat"><div class="k"><i class="nt-key ${cls}"></i>${label}</div><b id="nt-${k}">…</b>
      <div class="s" id="nt-${k}-s" title="Em megabits por segundo, a unidade dos planos de internet">Medindo…</div></div>`;
    return `<h2>Uso da rede agora</h2>
      <div class="nt" id="n-live"><div class="nt-grid">
        <div class="card nt-chart">
          <div class="nt-stats">${stat("d", "down", "Download")}${stat("u", "up", "Upload")}<div class="nt-tot" id="nt-tot"></div></div>
          <div class="nt-plot" id="nt-plot"><canvas id="nt-chart" aria-label="Gráfico de download e upload do último minuto" role="img"></canvas><div class="nt-tip" id="nt-tip" hidden></div></div>
        </div>
        <div class="card nt-apps">
          <div class="nt-apphead"><b>Apps usando a rede</b><span class="nt-mode" id="nt-mode"></span></div>
          <div class="nt-cols" id="nt-cols"></div>
          <div class="nt-list" id="nt-list"><div class="nt-empty">Lendo…</div></div>
          <div id="nt-note"></div>
        </div>
      </div></div>`;
  }

  function push(d, u) {
    L.d.push(d); L.u.push(u);
    if (L.d.length > SPAN) { L.d.splice(0, L.d.length - SPAN); L.u.splice(0, L.u.length - SPAN); }
  }
  // uma leitura nova: soma só as placas que aparecem nas duas leituras (placa que liga no meio não vira pico falso)
  function addSample(r) {
    const p = L.prev;
    L.prev = r;
    if (!p || !(r.t - p.t > 0.2)) return false;
    const dt = r.t - p.t, slots = Math.max(1, Math.min(SPAN, Math.round(dt)));   // um ponto por segundo no gráfico
    let rd = 0, ru = 0, common = false;
    if (r.nics && p.nics) {
      for (const k in r.nics) {
        const a = r.nics[k], b = p.nics[k];
        if (!b) continue;
        common = true;
        rd += Math.max(0, a[0] - b[0]);
        ru += Math.max(0, a[1] - b[1]);
      }
      if (!Object.keys(r.nics).length && !Object.keys(p.nics).length) common = true;   // nenhuma placa contou nada ainda: 0 B/s
    } else { common = true; rd = Math.max(0, r.recv - p.recv); ru = Math.max(0, r.sent - p.sent); }
    if (common) { L.tot.d += rd; L.tot.u += ru; }
    // placa trocou, ou a tela ficou parada mais de 3 s (minimizada): a média desse tempo não é a velocidade de agora.
    // Buraco no gráfico e o número volta a "Medindo…" até a próxima leitura.
    if (!common || dt > 3) {
      for (let i = slots; i > 0; i--) push(null, null);
      L.cur = null;
      return slots;
    }
    L.cur = { d: rd / dt, u: ru / dt };
    L.peak = Math.max(L.peak, L.cur.d);
    for (let i = slots; i > 0; i--) push(L.cur.d, L.cur.u);   // leitura que atrasou (2 s): o mesmo valor nos dois segundos, sem buraco
    return slots;
  }

  function paintStats() {
    const set = (k, n) => {
      const b = $("#nt-" + k), s = $("#nt-" + k + "-s");
      if (!b) return;
      const [v, unit] = rateParts(n);
      b.innerHTML = unit ? `${v}<small>${unit}</small>` : v;
      s.textContent = n === null || n === undefined ? "Medindo…" : mbps(n);
    };
    set("d", L.cur ? L.cur.d : null);
    set("u", L.cur ? L.cur.u : null);
    const t = $("#nt-tot");
    if (t) t.innerHTML = `<div class="k">Desde que abriu esta tela</div>
      <div class="nt-trow"><span>Baixado</span><b>${bytesBR(L.tot.d)}</b></div>
      <div class="nt-trow"><span>Enviado</span><b>${bytesBR(L.tot.u)}</b></div>
      <div class="nt-trow"><span>Pico de download</span><b>${L.peak ? rate(L.peak) : "…"}</b></div>`;
  }

  // escala do eixo: topo "redondo" na unidade certa (2,5 MB/s, 10 KB/s...), com pelo menos 16 KB/s para o ruído de fundo não parecer pico
  function scale(max) {
    const v0 = Math.max(max * 1.08, 16 * 1024);
    const unit = [1073741824, 1048576, 1024, 1].find((x) => v0 >= x) || 1;
    const v = v0 / unit, raw = v / 3, p = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((k) => k * p).find((s) => s >= raw);
    return { top: Math.ceil(v / step) * step * unit, step: step * unit };
  }
  // curva monotônica (Fritsch-Carlson): passa por todos os pontos e nunca inventa pico nem vale entre eles
  function curve(ctx, pts) {
    const n = pts.length;
    ctx.moveTo(pts[0][0], pts[0][1]);
    if (n === 1) { ctx.lineTo(pts[0][0] + 0.01, pts[0][1]); return; }
    const dx = [], m = [], t = [];
    for (let i = 0; i < n - 1; i++) { dx[i] = pts[i + 1][0] - pts[i][0]; m[i] = (pts[i + 1][1] - pts[i][1]) / dx[i]; }
    t[0] = m[0]; t[n - 1] = m[n - 2];
    for (let i = 1; i < n - 1; i++) t[i] = m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2;
    for (let i = 0; i < n - 1; i++) {
      if (m[i] === 0) { t[i] = 0; t[i + 1] = 0; continue; }
      const a = t[i] / m[i], b = t[i + 1] / m[i], s = a * a + b * b;
      if (s > 9) { const k = 3 / Math.sqrt(s); t[i] = k * a * m[i]; t[i + 1] = k * b * m[i]; }
    }
    for (let i = 0; i < n - 1; i++) {
      const h = dx[i] / 3;
      ctx.bezierCurveTo(pts[i][0] + h, pts[i][1] + t[i] * h, pts[i + 1][0] - h, pts[i + 1][1] - t[i + 1] * h, pts[i + 1][0], pts[i + 1][1]);
    }
  }
  // trechos seguidos sem buraco: [[x, y], ...]
  function runs(arr, X, Y) {
    const out = [];
    let cur = null;
    arr.forEach((v, i) => {
      if (v === null) { cur = null; return; }
      if (!cur) out.push((cur = []));
      cur.push([X(i), Y(v)]);
    });
    return out;
  }
  function drawChart() {
    const box = $("#nt-plot"), cv = $("#nt-chart");
    if (!box || !cv) return;
    const W = box.clientWidth, H = box.clientHeight, dpr = window.devicePixelRatio || 1;
    if (!W || !H) return;
    if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    const accent = css("--accent") || "#c6f24e", upCol = css("--soft") || "#c9cbd1", grid = css("--line-2") || "#2a2d33", faint = css("--faint") || "#8a8e96", panel = css("--panel") || "#15171a";
    const font = "11px " + (css("--font") || "'Segoe UI', sans-serif");
    const top = 18, bottom = H - 20, left = 0, right = W - 8;
    const n = L.d.length;
    const XA = (ago) => right - (ago / (SPAN - 1)) * (right - left);   // posição de "há X segundos"
    const X = (i) => XA(n - 1 - i);                                    // o gráfico enche da direita para a esquerda
    const max = Math.max(0, ...L.d.filter((v) => v !== null), ...L.u.filter((v) => v !== null));
    const sc = scale(max);
    const Y = (v) => bottom - (v / sc.top) * (bottom - top);
    // grade leve: linhas de valor (os rótulos vão por cima das linhas do gráfico, no fim)
    ctx.font = font; ctx.lineWidth = 1;
    for (let v = 0; v <= sc.top + 1e-6; v += sc.step) {
      const y = Math.round(Y(v)) + 0.5;
      ctx.strokeStyle = grid; ctx.globalAlpha = v === 0 ? 1 : 0.55;
      ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(W, y); ctx.stroke();
      ctx.globalAlpha = 1;
    }
    const labels = () => {                                             // contorno da cor do cartão: o texto fica legível sobre a curva
      ctx.font = font; ctx.textBaseline = "bottom"; ctx.textAlign = "left"; ctx.lineJoin = "round";
      for (let v = sc.step; v <= sc.top + 1e-6; v += sc.step) {
        const y = Math.round(Y(v)) + 0.5, t = rate(v).replace(/,0 /, " ");
        ctx.lineWidth = 4; ctx.strokeStyle = panel; ctx.strokeText(t, left + 2, y - 3);
        ctx.fillStyle = faint; ctx.fillText(t, left + 2, y - 3);
      }
    };
    for (let s = 15; s < SPAN; s += 15) {                              // marca a cada 15 s
      const x = Math.round(XA(s)) + 0.5;
      ctx.strokeStyle = grid; ctx.globalAlpha = 0.35;
      ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, bottom); ctx.stroke();
      ctx.globalAlpha = 1;
    }
    ctx.fillStyle = faint; ctx.textBaseline = "alphabetic";
    ctx.textAlign = "left"; ctx.fillText("1 min atrás", left + 2, H - 4);
    ctx.textAlign = "center"; ctx.fillText("30 s", XA(30), H - 4);
    ctx.textAlign = "right"; ctx.fillText("agora", right, H - 4);
    if (!n) return labels();
    // download: área chapada bem leve + linha; upload: só linha, num tom mais quieto
    const plot = L.plot;
    const plotX = plot ? (i) => XA(plot.d.length - 1 - i - plot.offset) : X;
    const dRuns = runs(plot ? plot.d : L.d, plotX, Y), uRuns = runs(plot ? plot.u : L.u, plotX, Y);
    ctx.save();
    ctx.beginPath(); ctx.rect(left, top - 2, right - left, bottom - top + 4); ctx.clip();
    ctx.lineJoin = "round"; ctx.lineCap = "round";
    ctx.fillStyle = accent; ctx.globalAlpha = 0.13;
    for (const r of dRuns) { ctx.beginPath(); curve(ctx, r); ctx.lineTo(r[r.length - 1][0], bottom); ctx.lineTo(r[0][0], bottom); ctx.closePath(); ctx.fill(); }
    ctx.globalAlpha = 1;
    ctx.strokeStyle = upCol; ctx.lineWidth = 1.5;
    for (const r of uRuns) { ctx.beginPath(); curve(ctx, r); ctx.stroke(); }
    ctx.strokeStyle = accent; ctx.lineWidth = 2;
    for (const r of dRuns) { ctx.beginPath(); curve(ctx, r); ctx.stroke(); }
    ctx.restore();
    labels();
    if (plot) return;
    // valor atual (ou o ponto sob o mouse) marcado com uma bolinha em cada linha. L.hover = segundos atrás
    const hv = L.hover >= 0 && L.hover < n ? n - 1 - L.hover : -1;
    const at = hv >= 0 ? hv : n - 1;
    if (hv >= 0) {
      const x = Math.round(X(at)) + 0.5;
      ctx.strokeStyle = faint; ctx.globalAlpha = 0.6; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, bottom); ctx.stroke(); ctx.globalAlpha = 1;
    }
    for (const [arr, col] of [[L.u, upCol], [L.d, accent]]) {
      if (arr[at] === null || arr[at] === undefined) continue;
      ctx.beginPath(); ctx.arc(X(at), Y(arr[at]), 4, 0, Math.PI * 2);
      ctx.fillStyle = col; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = panel; ctx.stroke();
    }
  }
  function stopChartMotion() {
    L.cancelChart?.();
    L.cancelChart = null;
    L.plot = null;
  }
  function slideChart(previous, slots) {
    stopChartMotion();
    if (!previous.d.length || L.hover >= 0 || L.cur === null) return drawChart();
    const d = previous.d.concat(L.d.slice(-slots)), u = previous.u.concat(L.u.slice(-slots));
    L.cancelChart = animateReading(300, (t) => {
      L.plot = t < 1 ? { d, u, offset: slots * (1 - t) } : null;
      drawChart();
    });
  }
  function hoverAt(e) {
    const box = $("#nt-plot");
    if (!box) return;
    const rect = box.getBoundingClientRect(), W = rect.width - 8;
    L.hoverX = e.clientX - rect.left;
    L.hover = Math.round(((W - L.hoverX) / W) * (SPAN - 1));       // segundos atrás sob o mouse
    stopChartMotion();
    paintTip();
    drawChart();
  }
  // dica do ponto sob o mouse; repintada a cada leitura nova (o gráfico anda e o segundo sob o mouse muda)
  function paintTip() {
    const box = $("#nt-plot"), tip = $("#nt-tip");
    if (!box || !tip || L.hover < 0) return;
    const n = L.d.length, i = n - 1 - L.hover;
    if (i < 0 || i >= n || L.d[i] === null) { tip.hidden = true; return; }
    tip.innerHTML = `<b>${L.hover ? `há ${L.hover} s` : "agora"}</b><span><i class="nt-key down"></i>${rate(L.d[i])}</span><span><i class="nt-key up"></i>${rate(L.u[i])}</span>`;
    tip.hidden = false;
    const width = box.clientWidth, x = L.hoverX, w = tip.offsetWidth;
    tip.style.transform = `translateX(${Math.max(0, Math.min(width - w, x < width / 2 ? x + 12 : x - w - 12))}px)`;
  }
  function leave() {
    const tip = $("#nt-tip");
    if (tip) tip.hidden = true;
    if (L.hover !== -1) { L.hover = -1; drawChart(); }
  }

  // ---- lista de apps: as linhas são reaproveitadas pelo nome, então a barra anda em vez de piscar
  function appRow(mode) {
    const el = document.createElement("div");
    el.className = "nt-row";
    el.innerHTML = mode === "conn"
      ? '<div class="n"><div class="nm"></div><div class="nt-bar"><i class="c"></i></div></div><div class="r c"></div>'
      : '<div class="n"><div class="nm"></div><div class="nt-bar"><i class="d"></i><i class="u"></i></div></div><div class="r d"></div><div class="r u"></div>';
    return el;
  }
  // troca o HTML só quando ele muda: refazer a cada resposta tirava o foco do botão e podia perder o clique no meio
  const setHtml = (el, html) => {
    if (!el || el._html === html) return false;
    el._html = html; el.innerHTML = html;
    return true;
  };
  function paintApps() {
    const box = $("#nt-list"), cols = $("#nt-cols"), note = $("#nt-note"), modeEl = $("#nt-mode");
    if (!box) return;
    const r = L.top, mode = r ? r.mode : "";
    const conn = mode === "conn";
    modeEl.textContent = !r ? "" : conn ? "conexões abertas agora" : r.starting ? "" : "velocidade agora";
    cols.className = "nt-cols" + (conn ? " conn" : "");
    setHtml(cols, conn ? "<span>App</span><span>Conexões</span>" : "<span>App</span><span>Download</span><span>Upload</span>");
    box.classList.toggle("conn", conn);
    if (L.rowsMode !== mode) { L.rows = new Map(); L.rowsMode = mode; box.innerHTML = ""; box._html = null; }
    const rows = r ? (r.rows || []).slice(0, 6) : [];
    if (!rows.length) {
      L.rows = new Map();
      const msg = !r ? "Lendo…" : r.starting ? "Ligando a medição por app…" : conn ? "Nenhum app com conexão aberta agora." : "Nenhum app usou a rede nos últimos segundos.";
      setHtml(box, `<div class="nt-empty">${esc(msg)}</div>`);
    } else {
      box._html = null;                              // a lista agora é montada linha a linha
      const e = $(".nt-empty", box);
      if (e) e.remove();
      const val = (a) => (conn ? a.conns || 0 : (a.down || 0) + (a.up || 0));
      const max = Math.max(1, ...rows.map(val));
      const seen = new Set();
      for (const [i, a] of rows.entries()) {
        const key = (a.name || "").toLowerCase() || "(fechado)";
        let el = L.rows.get(key);
        if (!el) { el = appRow(mode); L.rows.set(key, el); }
        const nm = $(".nm", el);
        setHtml(nm, esc(a.label || a.name) + (a.label && a.label !== a.name && a.name ? ` <span>${esc(a.name)}</span>` : ""));
        nm.title = a.name || a.label;
        if (conn) {
          $(".nt-bar .c", el).style.width = (val(a) / max) * 100 + "%";
          $(".r.c", el).textContent = a.conns;
        } else {
          $(".nt-bar .d", el).style.width = ((a.down || 0) / max) * 100 + "%";
          $(".nt-bar .u", el).style.width = ((a.up || 0) / max) * 100 + "%";
          const rd = $(".r.d", el), ru = $(".r.u", el);
          rd.textContent = rate(a.down || 0); ru.textContent = rate(a.up || 0);
          rd.classList.toggle("zero", !a.down); ru.classList.toggle("zero", !a.up);
        }
        // só move a linha que saiu do lugar: tirar e pôr de volta no DOM cancela a animação da barra
        const at = box.children[i];
        if (at !== el) box.insertBefore(el, at || null);
        seen.add(key);
      }
      for (const [k, el] of L.rows) if (!seen.has(k)) { el.remove(); L.rows.delete(k); }
    }
    const nh = !r || r.starting ? ""
      : conn && !r.admin ? `<div class="nt-note ask"><div class="t">${esc(r.note || "")}</div><button class="ghost sm" id="nt-admin">Reabrir como administrador</button></div>`
      : conn ? `<div class="nt-note">${esc(r.note || "")}</div>`
      : '<div class="nt-note">Medido pelo próprio Windows a cada segundo (TCP e UDP). Tráfego do PC com ele mesmo fica de fora.</div>';
    if (setHtml(note, nh)) {
      const adm = $("#nt-admin", note);
      if (adm) adm.onclick = () => { const b = document.getElementById("adminBtn"); if (b) b.click(); else api.relaunch_admin(); };
    }
  }

  async function pullRate() {
    if (L.rateBusy && Date.now() - L.rateAt < 10000) return;      // uma chamada por vez (10 s sem resposta: tenta de novo)
    const canvas = $("#nt-chart");
    L.rateBusy = true; L.rateAt = Date.now();
    try {
      const r = await api.net_rate();
      if (!canvas || !alive() || !r || $("#nt-chart") !== canvas) return;
      const previous = { d: [...L.d], u: [...L.u] };
      const slots = addSample(r);
      if (slots) { paintStats(); paintTip(); slideChart(previous, slots); }
    } catch (e) { console.error("net_rate", e); } finally { L.rateBusy = false; }
  }
  async function pullTop() {
    const gap = L.top && L.top.mode === "conn" ? 2900 : 900;      // contar conexões pesa mais: a cada 3 s
    if ((L.topBusy && Date.now() - L.topAt < 10000) || (!L.topBusy && Date.now() - L.topAt < gap)) return;
    L.topBusy = true; L.topAt = Date.now();
    try {
      const r = await api.net_top();
      if (!alive() || !r || !$("#nt-list")) return;
      L.top = r; paintApps();
    } catch (e) { console.error("net_top", e); } finally { L.topBusy = false; }
  }
  function tick() {
    if (!alive() || !$("#nt-chart")) return stopLive();
    if (document.hidden) return;                                   // minimizado: não mede (o medidor por app desliga sozinho)
    pullRate(); pullTop();
  }
  function startLive() {
    stopLive();
    const box = $("#nt-plot");
    if (!box) return;
    if (window.ResizeObserver) { L.ro = new ResizeObserver(() => drawChart()); L.ro.observe(box); }   // menu abre/fecha, janela muda
    box.onmousemove = hoverAt;
    box.onmouseleave = leave;
    L.timer = setInterval(tick, 1000);
    tick();
  }
  function stopLive() {
    clearInterval(L.timer); L.timer = null;
    if (L.ro) { L.ro.disconnect(); L.ro = null; }
    stopChartMotion();
  }
  function resetLive() {
    Object.assign(L, { prev: null, d: [], u: [], cur: null, tot: { d: 0, u: 0 }, peak: 0, top: null, topAt: 0, rows: new Map(), rowsMode: "", hover: -1 });
  }

  // ------------------------------------------------------------ Wi-Fi e adaptadores
  function signalVerdict(s) {
    if (s >= 70) return ["Excelente", "#c6f24e"];
    if (s >= 45) return ["Bom", "#a3e635"];
    if (s >= 25) return ["Fraco: chegue mais perto do roteador ou use a rede de 5 GHz", "#e5a93b"];
    return ["Muito fraco: a conexão vai cair e travar", "#ef6b78"];
  }
  function paintWifi() {
    const box = $("#n-wifi");
    if (!box) return;
    const d = S.scan;
    if (!d) {
      box.innerHTML = S.scanErr ? '<div class="set" style="padding:0"><div class="t muted">Não consegui ler os adaptadores agora.</div><button class="ghost" id="n-retry">Tentar de novo</button></div>'
        : '<div class="muted">Lendo os adaptadores…</div>';
      const rt = $("#n-retry");
      if (rt) rt.onclick = () => { S.scanErr = false; paintAll(); load(); };
      return;
    }
    let html = (d.adapters || []).map((a) => `<div class="drv"><span style="flex:1;min-width:0"><b>${esc(a.Name)}</b>
      <span class="muted">${esc(a.InterfaceDescription)}</span></span><span class="muted">${esc(String(a.LinkSpeed || "").replace(/(\d)\.(\d)/, "$1,$2"))}</span>
      <span class="pill ${a.Status === "Up" ? "ok" : "care"}">${a.Status === "Up" ? "Ligado" : "Desconectado"}</span></div>`).join("") || '<div class="muted">Nenhum adaptador de rede encontrado.</div>';
    const w = d.wifi;
    if (w && w.status === "ok") {
      const [txt, col] = signalVerdict(w.signal);
      html += `<div style="margin-top:10px"><b>Sinal do Wi-Fi “${esc(w.ssid)}”: ${w.signal}%</b> <span style="color:${col}">${esc(txt)}</span>
        <div class="meter" style="margin:8px 0"><i style="width:${w.signal}%;background:${col}"></i></div>
        <div class="muted">Velocidade de conexão: ${w.rx} Mbps recebendo • ${w.tx} Mbps enviando${w.radio ? " • " + esc(w.radio) : ""}</div></div>`;
    } else if (w && w.status === "blocked") {
      // sem Localização o Windows não entrega a % do sinal (nem como administrador); a velocidade do adaptador, acima, continua valendo
      html += `<div class="set" style="margin-top:10px;padding:8px 0"><div class="t muted">O Windows não mostra a % do sinal do Wi-Fi sem a Localização ligada (o app não usa a sua localização). Sem ela, use a velocidade de conexão de cada adaptador, na lista acima: quanto mais perto do máximo do seu Wi-Fi, melhor o sinal.</div>
        <button class="ghost" id="n-loc">Abrir Localização</button></div>`;
    }
    if ((d.txpower || []).length) {      // só aparece o que ficou fora do padrão do driver (versões antigas deixavam mudar)
      html += '<div style="margin-top:12px"><b>Potência do Wi-Fi fora do padrão</b><div class="muted">Mudar a potência de transmissão não deixa a internet mais rápida e pode piorar o sinal. Recomendo voltar ao padrão do driver.</div>' + d.txpower.map((t, i) => `<div class="set" style="padding:8px 0">
        <div class="t"><b>${esc(t.DisplayName)}</b> <span class="muted">(${esc(t.Name)}) • agora: ${esc(t.DisplayValue)} • padrão: ${esc(t.DefaultDisplayValue)}</span></div>
        <button class="ghost" data-txgo="${i}">Voltar ao padrão${adminTag()}</button></div>`).join("") + "</div>";
    }
    box.innerHTML = html;
    const loc = $("#n-loc");
    if (loc) loc.onclick = () => api.net_open("location");
    $$("[data-txgo]", box).forEach((b) => (b.onclick = async () => {
      const t = d.txpower[+b.dataset.txgo];
      busy(1); const r = await api.net_tx_reset(t.Name, t.RegistryKeyword); busy(-1);
      if (ok(r)) { toast("" + r.msg); load(); }
    }));
  }

  // ------------------------------------------------------------------- DNS
  function paintDns() {
    const box = $("#n-dns");
    if (!box) return;
    const now = S.scan && S.scan.dns_now && S.scan.dns_now.length ? S.scan.dns_now.map((c) => `${esc(c.name)}: ${esc([].concat((c.servers && c.servers.value) || c.servers || []).join(", ") || "automático")}`).join(" • ")
      : S.scan ? "não consegui ler (nenhum adaptador ligado?)" : S.scanErr ? "não consegui ler" : "lendo…";
    let html = `<div class="muted">DNS é a “agenda telefônica” da internet: quanto mais rápido ele responde, mais rápido os sites começam a abrir. Não muda o ping dos jogos nem a velocidade de download. Seu DNS agora: ${now}</div>
      <div class="tools" style="margin-top:12px"><button class="btn" id="n-dnstest" ${S.dnsBusy ? "disabled" : ""}>${S.dnsBusy ? esc(S.dnsProg || "Testando…") : "Testar e achar o melhor"}</button>
        <button class="ghost" id="n-dnsreset">Voltar ao automático${adminTag()}</button></div>`;
    if (S.dns) {
      const res = S.dns.results, worst = Math.max(...res.map((r) => r.ms || 0), 1), best = res.find((r) => r.ms !== null);
      if (!best) html += '<div class="muted" style="margin-top:12px">Nenhum servidor respondeu. Sem internet ou a rede bloqueia consulta de DNS.</div>';
      else {
        const used = res.find((r) => r.in_use && r.ms !== null);
        html += `<div style="margin-top:12px"><b>Mais rápido: ${esc(best.name)} (${best.ms} ms)</b>${used && used !== best && used.ms > best.ms * 1.15 ? ` <span class="muted">• o seu responde em ${used.ms} ms: dá pra ganhar uns ${Math.round(used.ms - best.ms)} ms por consulta</span>` : ""}</div>
        <div style="margin-top:6px">${res.map((r, i) => `<div class="row slim" style="--cols:1fr 200px 80px 130px" data-i="${i}"><div style="min-width:0"><div class="name">${esc(r.name)}${r.in_use ? ' <span class="tag keep">Em uso</span>' : ""}</div><div class="why">${esc(r.note)} • ${esc(r.primary)}</div></div>
          <div class="meter"><i style="width:${r.ms === null ? 0 : Math.max(4, (r.ms / worst) * 100)}%"></i></div><div class="size">${r.ms === null ? "falhou" : r.ms + " ms"}</div>
          <div class="acts" style="opacity:1">${r.kind === "list" && r.ms !== null ? `<button class="mini" data-use="${i}">Usar este</button>` : ""}</div></div>`).join("")}</div>`;
        if (best.kind === "list") html += `<div class="tools" style="margin-top:8px"><button class="btn" id="n-dnsbest">Usar o mais rápido (${esc(best.name)})${adminTag()}</button></div>`;
      }
    }
    box.innerHTML = html;
    $("#n-dnstest").onclick = () => {
      if (S.dnsBusy) return;
      S.dnsBusy = true; S.dnsProg = "Testando…"; busy(1); paintDns(); api.net_dns_test();
      clearTimeout(S.dnsT);                      // o teste leva uns 10 s; sem resposta em 1 min (erro no Python), destrava o botão
      S.dnsT = setTimeout(() => { if (!S.dnsBusy) return; S.dnsBusy = false; busy(-1); paintDns(); toast("O teste de DNS não respondeu. Tente de novo."); }, 60000);
    };
    $("#n-dnsreset").onclick = async () => {
      if (!await confirmBox({ title: "Voltar o DNS ao automático?", body: "O seu PC volta a usar o DNS que o roteador/provedor manda. A conexão pode cair por 1 ou 2 segundos.", ok: "Voltar ao automático" })) return;
      busy(1); const r = await api.net_dns_reset(); busy(-1);
      if (ok(r)) { toast("" + r.msg); load(); }
    };
    const useDns = async (r) => {
      if (!await confirmBox({ title: `Usar o DNS ${r.name}?`, body: `Vou trocar o DNS dos adaptadores ligados para ${r.primary}${r.secondary ? " e " + r.secondary : ""}.\n\nA conexão pode cair por 1 ou 2 segundos. Dá pra voltar ao automático quando quiser. Redes de empresa e alguns provedores dependem do DNS deles: se algum site parar de abrir, volte ao automático.`, ok: "Trocar o DNS" })) return;
      busy(1); const res = await api.net_dns_set(r.primary, r.secondary); busy(-1);
      if (ok(res)) { toast("" + res.msg); load(); }
    };
    $$("[data-use]", box).forEach((b) => (b.onclick = () => useDns(S.dns.results[+b.dataset.use])));
    const bb = $("#n-dnsbest");
    if (bb) bb.onclick = () => useDns(S.dns.results.find((r) => r.ms !== null));
  }
  on("net:dns_progress", (d) => { S.dnsProg = `Testando… ${d.n}/${d.total}`; const b = $("#n-dnstest"); if (b) b.textContent = S.dnsProg; });
  on("net:dns", (d) => {
    clearTimeout(S.dnsT);
    if (d && Array.isArray(d.results)) S.dns = d;
    if (S.dnsBusy) { S.dnsBusy = false; busy(-1); }   // só devolve o "ocupado" que o clique pediu
    paintDns();
  });

  // ----------------------------------------------- Otimização de Entrega do Windows
  function paintDelivery() {
    const box = $("#n-do");
    if (!box) return;
    if (!S.scan) { box.innerHTML = `<div class="muted">${S.scanErr ? "Não consegui ler agora." : "Lendo…"}</div>`; return; }
    const d = S.scan.delivery || { p2p_off: false, cap: 0 };
    box.innerHTML = `<div class="set" style="padding:0"><div class="t"><b>Não repassar atualizações para outros PCs</b>${adminTag()}
        <div class="muted">Por padrão o Windows pode usar a sua internet pra mandar pedaços de atualização pra outros computadores. Desligar economiza sua banda de upload. As atualizações continuam chegando normalmente da Microsoft.</div></div>
        <div class="sw ${d.p2p_off ? "on" : ""}" id="n-p2p"></div></div>
      <div class="set" style="padding:12px 0 0"><div class="t"><b>Limitar o download de atualizações em segundo plano</b>${adminTag()}
        <div class="muted">Windows Update e Microsoft Store passam a usar no máximo essa parte da sua internet quando baixam sozinhos. Vale no próximo download.</div></div>
        <select id="n-cap">${[[0, "Sem limite"], [10, "10%"], [25, "25%"], [50, "50%"], [75, "75%"]].map(([v, t]) => `<option value="${v}" ${v === d.cap ? "selected" : ""}>${t}</option>`).join("")}</select></div>`;
    const apply = async (patch) => {
      busy(1); const r = await api.net_delivery_set(patch.p2p_off === undefined ? null : patch.p2p_off, patch.cap === undefined ? null : patch.cap); busy(-1);
      if (!alive()) return;
      if (ok(r)) { S.scan.delivery = { p2p_off: r.p2p_off, cap: r.cap }; toast("" + r.msg); }
      paintDelivery();
    };
    $("#n-p2p").onclick = () => apply({ p2p_off: !d.p2p_off });
    $("#n-cap").onchange = (e) => apply({ cap: +e.target.value });
  }

  // --------------------------------------------------- limite de programas (QoS)
  function paintLimits() {
    const box = $("#n-lim");
    if (!box) return;
    const lim = (S.scan && S.scan.limits) || [];
    let html = `<div class="card adminnote" style="background:#2c1a20"><div class="t"><b>Cuidado: isso pode causar instabilidade</b>
      <div class="muted">O limite segura o que o programa ENVIA (upload) e marca o tráfego dele como de baixa prioridade. O Windows não limita o que ele baixa. Se limitar demais, o programa fica lento, chamadas de vídeo e jogos online podem travar ou cair. Não limite navegador de trabalho, jogos nem o que você está usando agora. O limite vale até reiniciar o PC ou até você remover aqui.</div></div></div>
      <div class="tools" style="margin-top:10px"><button class="ghost" id="n-apps">Escolher um programa para limitar</button></div>`;
    if (S.apps) {
      html += S.apps.length ? `<div style="margin-top:6px">${S.apps.map((a, i) => `<div class="row slim" style="--cols:1fr 170px 130px 110px"><div style="min-width:0"><div class="name">${esc(a.name)}</div><div class="why">${a.conns} ${a.conns === 1 ? "conexão" : "conexões"} • ${a.hosts} ${a.hosts === 1 ? "servidor" : "servidores"} • ${fmt(a.mem)} de memória</div></div>
        <select data-lim="${i}">${[[64, "64 KB/s (bem lento)"], [128, "128 KB/s"], [256, "256 KB/s"], [512, "512 KB/s"], [1024, "1 MB/s"], [2048, "2 MB/s"]].map(([v, t]) => `<option value="${v}" ${v === 256 ? "selected" : ""}>${t}</option>`).join("")}</select>
        <div></div><div class="acts" style="opacity:1"><button class="mini red" data-limgo="${i}">Limitar</button></div></div>`).join("")}</div>` : '<div class="muted" style="margin-top:10px">Nenhum programa com conexão aberta agora.</div>';
    }
    if (lim.length) {
      html += `<h2 style="margin-top:14px">Limites ativos</h2>${lim.map((l) => `<div class="drv"><span style="flex:1"><b>${esc(l.AppPathNameMatchCondition)}</b>
        <span class="muted">• envio até ${Math.round(l.ThrottleRateActionBitsPerSecond / 8 / 1024)} KB/s</span></span><button class="mini" data-unlim="${esc(l.Name)}">Remover limite</button></div>`).join("")}`;
    }
    box.innerHTML = html;
    $("#n-apps").onclick = async () => {
      busy(1); const a = await api.net_apps(); busy(-1);
      if (!alive()) return;
      S.apps = Array.isArray(a) ? a : []; paintLimits();
    };
    $$("[data-limgo]", box).forEach((b) => (b.onclick = async () => {
      const a = S.apps[+b.dataset.limgo], kb = +$(`[data-lim="${b.dataset.limgo}"]`).value;
      if (!await confirmBox({ title: `Limitar ${a.name}?`, body: `O envio dele fica limitado a ${kb} KB/s e o tráfego vira de baixa prioridade.\n\nPode deixar o programa lento ou instável. Vale até reiniciar o PC. Você remove o limite na mesma tela.`, ok: "Limitar", danger: true })) return;
      busy(1); const r = await api.net_limit(a.name, kb); busy(-1);
      if (!alive()) return;
      if (ok(r)) { if (S.scan) S.scan.limits = r.limits || []; toast("" + r.msg); paintLimits(); }
    }));
    $$("[data-unlim]", box).forEach((b) => (b.onclick = async () => {
      busy(1); const r = await api.net_unlimit(b.dataset.unlim); busy(-1);
      if (!alive()) return;
      if (ok(r)) { if (S.scan) S.scan.limits = r.limits || []; toast("" + r.msg); paintLimits(); }
    }));
  }

  // --------------------------------------------------------------- drivers
  const brDate = (d) => (/^\d{4}-\d{2}-\d{2}$/.test(d || "") ? d.split("-").reverse().join("/") : d || "");   // 2021-03-01 -> 01/03/2021
  const items = (n) => `${n} ${n === 1 ? "item" : "itens"}`;
  function paintDrivers() {
    const box = $("#n-drv");
    if (!box) return;
    let html = S.drivers === null ? '<div class="muted">Lendo os drivers de rede…</div>' : S.drivers.length ? S.drivers.map((d, i) => `<div class="row slim" style="--cols:1fr 100px 170px 140px" data-d="${i}"><div style="min-width:0"><div class="name">${esc(d.DeviceName)}</div>
        <div class="why">${esc(d.Manufacturer)} • versão ${esc(d.DriverVersion)}</div></div><div class="why">${esc(brDate(d.date))}</div>
        <div><span class="pill ${d.age > 3 ? "care" : "ok"}">${d.age > 3 ? "ANTIGO • " : ""}${(+d.age || 0).toFixed(1).replace(".", ",")} anos</span></div>
        <div class="acts" style="opacity:1"><button class="mini" data-find="${i}">Procurar no site</button></div></div>`).join("") : '<div class="muted">Nenhum driver de rede de fabricante encontrado.</div>';
    html += `<div class="tools" style="margin-top:10px"><button class="ghost" id="n-drvupd" ${S.drvBusy ? "disabled" : ""}>${S.drvBusy ? "Procurando… (até 1 min)" : "Procurar drivers no Windows Update"}</button>
      <button class="btn" id="n-drvwu">Baixar drivers pelo Windows Update</button><button class="ghost" id="n-devmgr">Gerenciador de Dispositivos</button></div>`;
    if (S.drvUpd) {
      html += S.drvUpd.error ? `<div class="muted" style="margin-top:10px">Não consegui consultar o Windows Update: ${esc(S.drvUpd.error)}</div>`
        : (S.drvUpd.updates || []).length ? `<div style="margin-top:10px"><b>O Windows Update tem ${items(S.drvUpd.updates.length)} de driver ou rede esperando:</b>${S.drvUpd.updates.map((u) => `<div class="why" style="white-space:normal">• ${esc(u.Title)} (${fmt(u.Size)})</div>`).join("")}
          <div class="muted">Clique em “Baixar drivers pelo Windows Update” pra instalar.</div></div>`
        : `<div class="muted" style="margin-top:10px">O Windows Update não tem driver de rede novo pra você (${S.drvUpd.total === 1 ? "de 1 atualização pendente" : `de ${S.drvUpd.total} atualizações pendentes`} no total).</div>`;
    }
    box.innerHTML = html;
    $$("[data-find]", box).forEach((b) => (b.onclick = () => api.net_driver_search(S.drivers[+b.dataset.find].DeviceName)));
    $("#n-drvupd").onclick = () => {
      if (S.drvBusy) return;
      S.drvBusy = true; busy(1); paintDrivers(); api.net_driver_updates();
      clearTimeout(S.drvT);                      // leva até 1 min; sem resposta em 3 min (erro no Python), destrava
      S.drvT = setTimeout(() => { if (!S.drvBusy) return; S.drvBusy = false; busy(-1); S.drvUpd = { error: "o Windows Update não respondeu." }; paintDrivers(); }, 180000);
    };
    $("#n-drvwu").onclick = () => { api.net_open("wu"); toast("Abrindo o Windows Update. Os drivers ficam em “Atualizações opcionais”."); };
    $("#n-devmgr").onclick = () => api.net_open("devmgr");
  }
  on("net:drivers", (d) => { S.drivers = Array.isArray(d) ? d : []; paintDrivers(); });
  on("net:drvupd", (d) => {
    clearTimeout(S.drvT);
    S.drvUpd = d && (d.error || Array.isArray(d.updates)) ? d : { error: "resposta vazia." };
    if (S.drvBusy) { S.drvBusy = false; busy(-1); }
    paintDrivers();
  });

  // ---------------------------------------------------------------- reparos
  function paintRepair() {
    const box = $("#n-fix");
    if (!box) return;
    box.innerHTML = `<div class="muted">Internet lenta, caindo ou “sem acesso”? Estes comandos do próprio Windows resolvem a maioria dos casos. Cada um mostra o que está fazendo no quadro abaixo.</div>
      <div class="tools" style="margin-top:12px">
        <button class="btn" data-fix="renew" ${S.repairing ? "disabled" : ""}>Renovar conexão e limpar DNS</button>
        <button class="ghost" data-fix="reset" ${S.repairing ? "disabled" : ""}>Resetar a pilha de rede${adminTag()}</button>
        <button class="ghost" data-fix="all" ${S.repairing ? "disabled" : ""}>Reparo completo${adminTag()}</button></div>
      <div class="muted" style="margin-top:8px"><code>ipconfig /release</code> • <code>ipconfig /renew</code> • <code>ipconfig /flushdns</code> • <code>netsh int ip reset</code> • <code>netsh winsock reset</code></div>
      <div class="logbox" id="n-log" style="margin-top:10px"></div>`;
    $("#n-log").textContent = S.log;
    $$("[data-fix]", box).forEach((b) => (b.onclick = async () => {
      const kind = b.dataset.fix;
      const text = {
        renew: ["Renovar a conexão?", "Vou soltar o IP, pedir um novo e limpar o cache de DNS. A internet cai por alguns segundos. Salve downloads e pare chamadas de vídeo ou jogos online antes."],
        reset: ["Resetar a pilha de rede?", "Roda netsh int ip reset e netsh winsock reset. Isso apaga IP fixo e ajustes de rede (inclusive de alguns VPNs e proxies) e você PRECISA reiniciar o PC depois. Só vale a pena se a internet está com problema e os outros reparos não resolveram."],
        all: ["Fazer o reparo completo?", "Renova a conexão e depois reseta a pilha de rede (os 5 comandos). A internet cai e você PRECISA reiniciar o PC no fim. Use quando nada mais resolveu."],
      }[kind];
      if (!await confirmBox({ title: text[0], body: text[1], ok: "Executar", danger: kind !== "renew" })) return;
      if (kind !== "renew" && !isAdmin()) return toast("Precisa de administrador. Use “Reabrir como administrador”.");
      S.repairing = true; S.log = ""; busy(1); paintRepair();
      if (!await api.net_repair(kind)) { S.repairing = false; busy(-1); paintRepair(); toast("Não consegui começar."); }
    }));
  }
  on("net:log", (l) => { S.log += l + "\n"; const b = $("#n-log"); if (b) { b.textContent = S.log; b.scrollTop = 1e9; } });
  on("net:repair_done", () => { if (S.repairing) busy(-1); S.repairing = false; S.log += "\nTerminou.\n"; paintRepair(); });

  // ----------------------------------------------------------------- tela
  // cada seção isolada: uma falha não pode derrubar as outras
  const paintAll = () => {
    for (const paint of [paintWifi, paintDns, paintDelivery, paintLimits, paintDrivers, paintRepair]) {
      try { paint(); } catch (e) { console.error(paint.name, e); }
    }
  };
  async function load() {
    if (S.loading && Date.now() - S.loadAt < 45000) return;      // 45 s sem resposta: a leitura anterior travou, tenta de novo
    if (!S.loading) busy(1);
    S.loading = true; S.loadAt = Date.now();
    try {
      const r = await api.net_scan();                             // o cache (S.scan) só é trocado se a leitura der certo
      if (r && typeof r === "object") { S.scan = r; S.scanErr = false; } else S.scanErr = !S.scan;
    } catch (e) {
      console.error("net_scan", e);
      S.scanErr = !S.scan;
    } finally {
      S.loading = false; busy(-1);
    }
    if (alive()) paintAll();
  }
  // Ao voltar de minimizado o WebView pode ter pausado: repinta do cache na hora e confere se está atualizado
  document.addEventListener("visibilitychange", () => {
    if (document.hidden || !alive() || !$("#n-wifi")) return;
    paintAll();
    if (!S.scan || Date.now() - (S.loadAt || 0) > 30000) load();
  });

  return {
    mount(el) {
      el.innerHTML = head("Rede", "Deixe a internet mais rápida e estável. Mexe só em ajustes do Windows e dá pra desfazer tudo.") + `<div class="scroll">
        ${liveHtml()}
        ${card("n-wifi", "Wi-Fi e adaptadores", "")}
        ${card("n-dns", "Melhor DNS", "")}
        ${card("n-do", "Otimização de Entrega do Windows", "")}
        ${card("n-lim", "Limitar programas em segundo plano", "")}
        ${card("n-drv", "Drivers de rede", "")}
        ${card("n-fix", "Reparar a rede", "")}</div>`;
      paintAll();
      resetLive();
      try { paintStats(); paintApps(); drawChart(); } catch (e) { console.error("live", e); }
    },
    show() {
      startLive();
      load();
      if (S.drivers === null) api.net_drivers();
    },
    unmount() { stopLive(); },
  };
})();
