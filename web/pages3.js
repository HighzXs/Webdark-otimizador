// Telas: Espaço (abas Pastas, Duplicados, Downloads antigos) e Limpeza. As abas são reunidas em pages6.js.

const driveOptions = (sel) => ((window.INFO && window.INFO.drives) || ["C:\\"]).map((d) => `<option ${d === sel ? "selected" : ""}>${esc(d)}</option>`).join("");
const riskPill = (r) => `<span class="pill ${r.level}">${esc(r.label)}</span>`;

// ------------------------------------------------- tela de espera das medições
// Usada pela Limpeza e por Pastas enquanto o Python mede: porcentagem, barra, o que está sendo medido,
// a pasta lida agora (muda rápido), contadores e tempo. Os dados vêm dos eventos cl:progress e dirs:progress.
// Os números andam suavemente até o último valor recebido (o Python avisa no máximo ~15 vezes por segundo).
function scanWait(id) {
  const W = { t0: 0, timer: 0, raf: 0, last: 0, d: null, shown: { pct: 0, dirs: 0, files: 0, bytes: 0 } };
  const num = (n) => Math.round(n || 0).toLocaleString("pt-BR");
  // tamanho com vírgula decimal (64,4 MB), para não confundir com o ponto de milhar dos contadores ao lado (110.880)
  const dec = (v, d) => v.toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
  W.size = (n) => (n = Math.max(0, Math.round(n || 0))) >= 1073741824 ? dec(n / 1073741824, 1) + " GB"
    : n >= 1048576 ? dec(n / 1048576, 1) + " MB" : n >= 1024 ? dec(n / 1024, 0) + " KB" : n + " B";
  const clock = (ms) => { const s = Math.max(0, Math.floor(ms / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  // caminho cortado no meio: o começo some com reticências, o fim (as duas últimas pastas) fica sempre visível
  const split = (p) => {
    p = p || "";
    const parts = p.split("\\"), keep = parts.length > 3 ? 2 : 1;
    let head = parts.slice(0, -keep).join("\\"), tail = parts.slice(-keep).join("\\");
    if (head) head += "\\";
    if (tail.length > 72) { head += tail.slice(0, -71); tail = "…" + tail.slice(-71); }
    return [head, tail];
  };
  const el = (k) => $(`#${id} [data-w=${k}]`);
  // só a linha do item atual é anunciada (muda uma vez por item); a pasta e os contadores mudam rápido demais para isso
  W.html = (title, sub, aside = "") => `<div class="wait-screen" id="${id}">
      <div class="wait-main">
        <div class="wait-t"><b>${esc(title)}</b><span class="muted" data-w="sub">${esc(sub)}</span></div>
        <div class="wait-pct"><b data-w="pct">0</b><span>%</span></div>
        <div class="wait-bar" data-w="pbar" role="progressbar" aria-label="${esc(title)}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><i data-w="bar"></i></div>
        <div class="wait-now"><span aria-live="polite"><span class="muted" data-w="verb">Medindo:</span> <b data-w="name">Preparando…</b></span><span class="muted" data-w="count"></span></div>
        <div class="wait-path" data-w="path"><span data-w="pa"></span><span data-w="pb"></span></div>
        <div class="wait-stats">
          <div><span>Pastas lidas</span><b data-w="dirs">0</b></div>
          <div><span>Arquivos</span><b data-w="files">0</b></div>
          <div><span>Tamanho somado</span><b data-w="bytes">0 B</b></div>
          <div><span>Tempo</span><b data-w="time">0:00</b></div>
        </div>
      </div>${aside}
    </div>`;
  function tickTime() { const t = el("time"); if (t) t.textContent = clock(Date.now() - W.t0); }
  // começa uma medição nova (zera tudo) / volta para a aba no meio de uma medição (só religa o relógio)
  W.start = () => {
    W.t0 = Date.now(); W.d = null; W.shown = { pct: 0, dirs: 0, files: 0, bytes: 0 };
    cancelAnimationFrame(W.raf); W.raf = 0; W.last = 0;
    if (el("pct")) {          // a tela da medição anterior continua na página: tira o 100% e o caminho antigos
      const put = (k, v) => { el(k).textContent = v; };
      put("pct", "0"); put("verb", "Medindo:"); put("name", "Preparando…"); put("count", ""); put("pa", ""); put("pb", "");
      put("dirs", "0"); put("files", "0"); put("bytes", "0 B");
      el("path").title = ""; el("pbar").setAttribute("aria-valuenow", "0");
      const b = el("bar");      // a barra volta a zero sem animar para trás
      b.style.transition = "none"; b.style.width = "0%"; void b.offsetWidth; b.style.transition = "";
    }
    W.resume();
  };
  W.resume = () => { clearInterval(W.timer); W.timer = setInterval(tickTime, 500); tickTime(); W.paint(); };
  W.stop = () => { clearInterval(W.timer); W.timer = 0; cancelAnimationFrame(W.raf); W.raf = 0; W.last = 0; };
  W.elapsed = () => Date.now() - W.t0;
  // d: {pct, name?, verb?, count?, path, dirs, files, bytes}
  W.paint = (d) => {
    if (d) W.d = { ...(W.d || {}), ...d };
    const x = W.d;
    if (!x || !el("pct")) return;
    if (x.name !== undefined) el("name").textContent = x.name || "Preparando…";
    if (x.verb !== undefined) el("verb").textContent = x.verb;
    if (x.count !== undefined) el("count").textContent = x.count;
    const [a, b] = split(x.path);
    el("pa").textContent = a; el("pb").textContent = b; el("path").title = x.path || "";
    el("bar").style.width = Math.min(100, x.pct || 0) + "%";
    el("pbar").setAttribute("aria-valuenow", Math.floor(Math.min(100, x.pct || 0)));
    if (!W.raf) {
      if (reducedMotion.matches) step();
      else W.raf = requestAnimationFrame(step);
    }
  };
  // Anda 22% do que falta a cada 1/60 s, medido pelo relógio: a mesma velocidade em monitor de 60, 144 ou 240 Hz
  // (antes era 22% por quadro, então em 144 Hz os números corriam mais que o dobro e em PC travado quase paravam).
  function step(now = performance.now()) {
    W.raf = 0;
    const x = W.d, s = W.shown;
    if (!x || !el("pct")) return;
    const dt = W.last ? Math.min(100, now - W.last) : 16.7;
    const k22 = 1 - Math.pow(0.78, dt / 16.7);
    let moving = false;
    for (const k of ["pct", "dirs", "files", "bytes"]) {
      const want = x[k] || 0, gap = want - s[k];
      if (reducedMotion.matches || gap < 0.5) s[k] = want;
      else { s[k] += gap * k22; moving = true; }
    }
    W.last = moving ? now : 0;
    el("pct").textContent = Math.floor(Math.min(100, s.pct));
    el("dirs").textContent = num(s.dirs);
    el("files").textContent = num(s.files);
    el("bytes").textContent = W.size(s.bytes);
    if (moving) W.raf = requestAnimationFrame(step);
  }
  return W;
}

// ------------------------------------------------------------------- Pastas
SpaceTabs.dirs = (() => {
  const S = { path: null, items: [], loading: false };
  const W = scanWait("dirwait");
  function paint() {
    const box = $("#dirl");
    if (!box) return;
    $("#dpath").textContent = S.path || "";
    $("#dup").disabled = !S.path || S.path.replace(/\\$/, "").length <= 2;
    const wait = $("#dirwaitbox");
    wait.hidden = !S.loading;
    box.hidden = S.loading;
    if (S.loading) {
      if (!$("#dirwait")) wait.innerHTML = W.html("Medindo o tamanho de cada pasta", "Só leio o tamanho: nada é apagado. O disco inteiro pode levar 1 a 2 minutos.");
      W.paint({ name: S.path });
    } else if (!S.items.length) box.innerHTML = '<div class="empty">Esta pasta está vazia, ou o Windows não deixou ler o que tem dentro.</div>';
    else {
      const big = Math.max(...S.items.map((i) => i.size), 1);
      box.innerHTML = S.items.map((it, n) => `<div class="row slim" data-n="${n}" style="--cols:1fr 220px 100px 90px">
        <div class="name" style="${it.dir ? "cursor:pointer" : ""}" data-a="${it.dir ? "enter" : ""}">${esc(it.name)}</div>
        <div class="meter"><i style="width:${Math.max(2, (it.size / big) * 100)}%"></i></div>
        <div class="size">${fmt(it.size)}</div><div class="acts"><button class="mini" data-a="open">Abrir</button></div></div>`).join("");
    }
  }
  function scan(path) { if (!S.loading) busy(1); S.path = path; S.loading = true; W.start(); paint(); api.dirs_scan(path); }
  on("dirs:progress", (d) => {
    if (d.root !== S.path || !S.loading) return;
    W.paint({ pct: d.pct, path: d.path, dirs: d.dirs, files: d.files, bytes: d.bytes,
      count: d.total ? `${d.done} de ${d.total} ${d.total === 1 ? "item pronto" : "itens prontos"}` : "" });
  });
  on("dirs:list", (d) => { if (d.path !== S.path || !S.loading) return; S.items = d.items; S.loading = false; W.stop(); busy(-1); paint(); });
  return {
    mount(el) {
      el.innerHTML = `<div class="card bar2"><div class="fld"><label for="droot">Disco</label><select id="droot">${driveOptions(S.path)}</select></div>
        <button class="btn" id="dscan">Escanear</button><button class="ghost" id="dup">Subir uma pasta</button>
        <div class="fld grow"><label>Você está em</label><span class="muted" id="dpath" style="line-height:42px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis"></span></div></div>
        <div class="card" style="flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden"><div class="list" id="dirl"></div><div class="wait-box quick" id="dirwaitbox" hidden></div></div>`;
      $("#dscan").onclick = () => scan($("#droot").value);
      $("#dup").onclick = () => { let p = S.path.replace(/\\$/, ""); p = p.slice(0, p.lastIndexOf("\\")); if (p.length === 2) p += "\\"; if (p) scan(p); };
      $("#dirl").onclick = (e) => {
        const row = e.target.closest(".row"), a = e.target.dataset.a;
        if (!row) return;
        const it = S.items[+row.dataset.n];
        if (a === "enter") scan(it.path); else if (a === "open") api.reveal(it.path);
      };
      paint();
      if (S.loading) W.resume();
    },
    show() { if (!S.path && !S.loading) scan((window.INFO && window.INFO.drives[0]) || "C:\\"); },
    unmount() { W.stop(); },
  };
})();

// --------------------------------------------------------------- Duplicados
SpaceTabs.dups = (() => {
  const S = { groups: [], total: 0, marks: new Set(), scanning: false, done: false, progress: "", trashing: false };
  const W = workWait({ id: "dpwait", title: "Procurando arquivos repetidos", rows: 6,
    sub: "Primeiro junto os arquivos do mesmo tamanho; depois comparo o conteúdo deles. A busca continua se você trocar de tela.",
    steps: [["list", "Listando os arquivos"], ["compare", "Comparando o conteúdo dos parecidos"]] });
  const sizeOf = (p) => { for (const g of S.groups) if (g.files.some((f) => f.path === p)) return g.size; return 0; };
  function paint() {
    const box = $("#dupl");
    if (!box) return;
    if (S.scanning) W.put(box);
    else if (S.err && !S.groups.length) box.innerHTML = failBox("terminar a busca", S.err + " Clique em “Procurar” para tentar de novo.", false);
    else if (!S.groups.length) box.innerHTML = S.done ? '<div class="empty">Nenhum duplicado desse tamanho por aqui. <br>Tente “maiores que 1 MB” ou outra pasta.</div>'
      : '<div class="empty">Escolha onde procurar e clique em “Procurar”.<br>A busca continua sozinha se você trocar de tela.</div>';
    else box.innerHTML = S.groups.map((g) => `<div class="grp" style="padding-top:16px">${g.files.length} cópias de ${fmt(g.size)} • desperdício de ${fmt(g.size * (g.files.length - 1))}</div>` +
      g.files.map((f) => `<div class="row slim" data-p="${esc(f.path)}" style="--cols:44px 1fr 100px">
        <div class="cb ${S.marks.has(f.path) ? "on" : ""}" data-a="check"></div>
        <div style="min-width:0"><div class="name">${esc(f.path.split("\\").pop())}</div><div class="why" title="${esc(f.path)}">${esc(f.path.slice(0, f.path.lastIndexOf("\\")))}</div></div>
        <div class="why">${f.date}</div></div>`).join("")).join("");
    const total = [...S.marks].reduce((a, p) => a + sizeOf(p), 0);
    const b = $("#dupdel");
    b.disabled = !S.marks.size || S.scanning || S.trashing;
    b.hidden = !S.groups.length;                    // antes da busca o botão vermelho apagado ficava sozinho numa linha
    b.textContent = S.marks.size ? `Mandar ${plural(S.marks.size, "marcado", "marcados")} pra lixeira (${fmt(total)})` : "Mandar marcados pra lixeira";
    // curto: em janela pequena o texto longo virava 4 linhas espremidas ao lado do botão
    const inf = $("#dupinfo");
    inf.textContent = S.groups.length ? `${S.groups.length}${S.total > S.groups.length ? " de " + S.total : ""} ${S.groups.length === 1 && S.total <= 1 ? "grupo" : "grupos"} • a cópia sem marca fica` : "";
    inf.title = S.groups.length ? "Em cada grupo uma cópia fica sem marca: é a que sugiro manter." : "";
    $("#dupgo").disabled = S.scanning;
  }
  // dups:progress é texto do Python: "Listando arquivos… N candidatos" ou "Comparando i/total…"
  on("dups:progress", (t) => {
    S.progress = t;
    const cmp = /Comparando (\d+)\/(\d+)/.exec(t), lst = /(\d+) candidatos/.exec(t);
    if (cmp) { W.step("compare"); W.set({ count: `${nBR(+cmp[1])} de ${nBR(+cmp[2])} tamanhos`, pct: (+cmp[1] / Math.max(1, +cmp[2])) * 100 }); }
    else if (lst) W.set({ count: `${nBR(+lst[1])} arquivos do tamanho pedido` });
  });
  on("error", (msg) => { if (!S.scanning) return; S.scanning = false; S.err = msg; busy(-1); W.stop(); if (current === "dups") paint(); });   // "error" não tem dono: sem isso desenhava em outra aba
  on("dups:done", (d) => {
    if (S.scanning) busy(-1);
    S.groups = d.groups; S.total = d.total; S.scanning = false; S.done = true; W.stop();
    S.marks = new Set(d.groups.flatMap((g) => g.files.slice(1).map((f) => f.path)));
    paint();
    revealList($("#dupl"));
  });
  return {
    mount(el) {
      el.innerHTML = `<div class="card bar2"><div class="fld"><label for="dupwhere">Onde procurar</label>
        <select id="dupwhere"><option value="mine">Minhas pastas (Documentos, Downloads…)</option>${driveOptions("")}</select></div>
        <div class="fld"><label for="dupmin">Tamanho mínimo</label>
        <select id="dupmin"><option value="1">maiores que 1 MB</option><option value="10" selected>maiores que 10 MB</option><option value="100">maiores que 100 MB</option></select></div>
        <button class="btn" id="dupgo">Procurar</button><span class="muted" id="dupinfo" style="flex:1;align-self:center;min-width:120px"></span>
        <button class="btn red" id="dupdel" disabled>Mandar marcados pra lixeira</button></div>
        <div class="card" style="flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden"><div class="list" id="dupl"></div></div>`;
      $("#dupgo").onclick = () => { if (S.scanning) return; S.scanning = true; S.err = ""; S.done = false; S.groups = []; S.marks.clear(); S.progress = ""; W.start(); busy(1); paint(); api.dups_scan($("#dupwhere").value, +$("#dupmin").value); };
      $("#dupl").onclick = (e) => {
        const row = e.target.closest(".row");
        if (!row || e.target.dataset.a !== "check") return;
        const p = row.dataset.p, g = S.groups.find((x) => x.files.some((f) => f.path === p));
        if (S.marks.has(p)) S.marks.delete(p);
        else { S.marks.add(p); if (g.files.every((f) => S.marks.has(f.path))) { S.marks.delete(p); toast("Deixe pelo menos uma cópia de cada arquivo sem marcar."); } }
        paint();
      };
      $("#dupdel").onclick = async () => {
        const paths = [...S.marks], total = paths.reduce((a, p) => a + sizeOf(p), 0);
        if (!await confirmBox({ title: `Mandar ${plural(paths.length, "cópia", "cópias")} para a lixeira?`, body: `Libera ${fmt(total)}. Dá pra recuperar da lixeira do Windows.`, ok: "Mandar para a lixeira", danger: true })) return;
        // um envio por vez: o botão fica desligado até o Python responder (antes dava para mandar duas vezes)
        S.trashing = true; busy(1); paint();
        let r;
        try { r = await api.dups_trash(paths); } finally { S.trashing = false; busy(-1); }
        if (!r) { paint(); return toast("Não consegui mandar para a lixeira."); }
        const gone = new Set(r.done);
        S.groups = S.groups.map((g) => ({ ...g, files: g.files.filter((f) => !gone.has(f.path)) })).filter((g) => g.files.length > 1);
        S.marks = new Set([...S.marks].filter((p) => !gone.has(p)));
        paint();
        toast(r.failed.length ? `${r.done.length} ok, ${r.failed.length} falharam: ${r.failed[0].err}` : `${fmt(r.freed)} na lixeira`);
      };
      paint();
    },
  };
})();

// ---------------------------------------------------------- Downloads antigos
SpaceTabs.dl = (() => {
  const S = { rows: [], checked: new Set(), scanning: false, done: false, trashing: false };
  const W = workWait({ id: "dlwait", title: "Procurando downloads antigos", rows: 6,
    sub: "Leio a pasta Downloads e as pastas dentro dela. Só listo: você escolhe arquivo por arquivo.",
    steps: [["list", "Lendo a pasta Downloads"], ["risk", "Avaliando o risco de cada arquivo"]] });
  function paint() {
    const box = $("#dll");
    if (!box) return;
    if (S.scanning) W.put(box);
    else if (S.err && !S.done) box.innerHTML = failBox("ler a pasta Downloads", S.err + " Clique em “Listar” para tentar de novo.", false);
    else if (!S.done) box.innerHTML = '<div class="empty">Clique em “Listar”. Só listo: nada é apagado sozinho, você escolhe arquivo por arquivo.</div>';
    else if (!S.rows.length) box.innerHTML = '<div class="empty">Nada velho por aqui. </div>';
    else box.innerHTML = S.rows.map((r) => {
      const lock = r.level === "danger";
      return `<div class="row" data-id="${r.id}" style="--cols:44px 118px 1fr 100px 150px"><div class="cb ${S.checked.has(r.id) ? "on" : ""} ${lock ? "off" : ""}" data-a="check"></div><div>${riskPill(r)}</div>
        <div style="min-width:0"><div class="name">${esc(r.rel)}</div><div class="why">${esc(r.reason)}</div></div><div class="size">${fmt(r.size)}</div>
        <div class="acts"><button class="mini" data-a="show">Mostrar</button><button class="mini red" data-a="trash" ${lock ? "disabled" : ""}>${lock ? "Protegido" : "Lixeira"}</button></div></div>`;
    }).join("");
    $("#dlgo").disabled = S.scanning;
    $("#dlinfo").textContent = S.done ? `${plural(S.rows.length, "arquivo", "arquivos")} • ${fmt(S.rows.reduce((a, r) => a + r.size, 0))}` : "";
    const chosen = S.rows.filter((r) => S.checked.has(r.id)), safe = S.rows.filter((r) => r.level === "ok");
    const del = $("#dldel");
    del.hidden = !chosen.length || S.scanning;
    del.disabled = S.trashing;
    del.textContent = `Mandar ${plural(chosen.length, "marcado", "marcados")} pra lixeira (${fmt(chosen.reduce((a, r) => a + r.size, 0))})`;
    $("#dlsafe").hidden = !safe.length || S.scanning;
    $("#dlsafe").textContent = safe.every((r) => S.checked.has(r.id)) ? "Desmarcar todos" : `Marcar os ${safe.length} seguros`;
  }
  on("dl:progress", (d) => {
    if (d.risk != null) { W.step("risk"); W.set({ count: `${nBR(d.risk)} ${d.risk === 1 ? "arquivo" : "arquivos"}` }); }
    else W.set({ note: pathTail(d.dir), count: `${nBR(d.dirs)} ${d.dirs === 1 ? "pasta" : "pastas"} • ${nBR(d.found)} ${d.found === 1 ? "antigo" : "antigos"}` });
  });
  on("error", (msg) => { if (!S.scanning) return; S.scanning = false; S.err = msg; busy(-1); W.stop(); if (current === "dl") paint(); });   // "error" não tem dono: sem isso desenhava em outra aba
  on("dl:done", (rows) => { if (S.scanning) busy(-1); S.rows = rows; S.checked.clear(); S.scanning = false; S.done = true; W.stop(); paint(); revealList($("#dll")); });
  return {
    mount(el) {
      el.innerHTML = `<div class="card bar2"><div class="fld"><label for="dldays">Sem mexer há mais de</label><select id="dldays"><option value="30">30 dias</option><option value="60">60 dias</option>
        <option value="90" selected>90 dias</option><option value="180">180 dias</option><option value="365">1 ano</option></select></div>
        <button class="btn" id="dlgo">Listar</button><span class="muted" id="dlinfo" style="flex:1;align-self:center;min-width:160px"></span>
        <button class="ghost" id="dlsafe" hidden></button><button class="btn red" id="dldel" hidden></button></div>
        <div class="card" style="flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden"><div class="list" id="dll"></div></div>`;
      $("#dlgo").onclick = () => { if (S.scanning) return; S.scanning = true; S.err = ""; S.done = false; W.start(); busy(1); paint(); api.dl_scan(+$("#dldays").value); };
      $("#dlsafe").onclick = () => {
        const safe = S.rows.filter((r) => r.level === "ok");
        if (safe.every((r) => S.checked.has(r.id))) safe.forEach((r) => S.checked.delete(r.id));
        else safe.forEach((r) => S.checked.add(r.id));
        paint();
      };
      $("#dldel").onclick = async () => {
        const chosen = S.rows.filter((r) => S.checked.has(r.id) && r.level !== "danger"), total = chosen.reduce((a, r) => a + r.size, 0);
        const care = chosen.filter((r) => r.level === "care").length;
        if (!await confirmBox({ title: `Mandar ${plural(chosen.length, "arquivo", "arquivos")} para a lixeira?`, body: `Libera ${fmt(total)}. Dá pra recuperar da lixeira do Windows.` + (care ? `\n\n${care} deles estão como CUIDADO: confira antes.` : ""), ok: "Mandar para a lixeira", danger: care > 0 })) return;
        S.trashing = true; busy(1); paint();
        let res;
        try { res = await api.trash(chosen.map((r) => r.path)); } finally { S.trashing = false; busy(-1); }
        if (!res) { paint(); return toast("Não consegui mandar para a lixeira."); }
        const gone = new Set(res.done);
        S.rows = S.rows.filter((r) => !gone.has(r.path)); S.checked = new Set([...S.checked].filter((id) => S.rows.some((r) => r.id === id)));
        paint();
        toast(res.failed.length ? `${res.done.length} ok, ${res.failed.length} falharam: ${res.failed[0].err}` : `${fmt(res.freed)} na lixeira`);
      };
      $("#dll").onclick = async (e) => {
        const row = e.target.closest(".row");
        if (!row) return;
        const r = S.rows.find((x) => x.id === +row.dataset.id), a = e.target.dataset.a;
        if (a === "check") { if (r.level === "danger") return; S.checked.has(r.id) ? S.checked.delete(r.id) : S.checked.add(r.id); paint(); }
        else if (a === "show") api.reveal(r.path);
        else if (a === "trash") {
          if (!await confirmBox({ title: "Mandar para a lixeira?", body: `${r.label}: ${r.reason}\n\n${r.path}`, ok: "Mandar para a lixeira", danger: r.level === "care" })) return;
          const res = await api.trash([r.path]);
          if (res && res.done.length) { S.rows = S.rows.filter((x) => x.id !== r.id); paint(); toast(`${fmt(res.freed)} na lixeira`); }
          else toast(res && res.failed.length ? "" + res.failed[0].err : "Não consegui mandar para a lixeira.");
        }
      };
      paint();
    },
  };
})();

// ================================================================== LIMPEZA
Pages.clean = (() => {
  // scanning: a tela de espera está na frente (da análise até um instante depois de cl:sized)
  const S = { items: [], sizes: {}, checked: new Set(), sized: false, loading: false, scanning: false, cur: "", run: 0,
    running: false, log: "", pct: 0, extras: null };
  const isAdmin = () => !!(window.INFO && window.INFO.admin);
  const W = scanWait("clwait");
  const MIN_WAIT = 1200;          // a análise costuma levar menos de 1 s: a tela de espera fica pelo menos isso, sem piscar

  // lista lateral da tela de espera: o que já foi medido (com o tamanho), o que está sendo medido e o que falta
  function paintAside() {
    const ol = $("#clwait [data-w=list]");
    if (!ol) return;
    ol.innerHTML = S.items.length ? S.items.map((c) => {
      const size = S.sizes[c.key], st = size !== undefined ? "done" : c.key === S.cur ? "now" : "";
      return `<li class="${st}"><i></i><span>${esc(c.name)}</span><b>${st === "done" ? W.size(size) : st === "now" ? "medindo" : ""}</b></li>`;
    }).join("") : '<li><i></i><span>Montando a lista…</span><b></b></li>';
  }

  function paint() {
    const box = $("#cl");
    if (!box) return;
    $("#clwaitbox").hidden = !S.scanning;
    $("#clscroll").hidden = S.scanning;
    $("#clbar").hidden = S.scanning;
    $("#clre").disabled = S.scanning || S.running;     // analisar no meio da limpeza misturava as duas listas
    if (S.scanning) paintAside();
    box.innerHTML = S.scanning ? "" : !S.items.length ? '<div class="empty">Não consegui montar a lista. Tente “Analisar de novo”.</div>' : S.items.map((c) => {
      const locked = c.admin && !isAdmin(), size = S.sizes[c.key];
      return `<div class="card set" data-k="${c.key}" style="${locked ? "opacity:.55" : ""}"><div class="cb ${S.checked.has(c.key) ? "on" : ""}" data-a="check" ${locked ? 'title="Precisa de administrador"' : ""}></div>
        <div class="t"><b>${esc(c.name)}</b>${locked ? ' <span class="tag q">Precisa de admin</span>' : ""}<div class="muted">${esc(c.desc)}</div></div>
        <b style="min-width:90px;text-align:right">${size !== undefined ? fmt(size) : S.sized ? '<span class="muted">Não medido</span>' : "…"}</b></div>`;
    }).join("");
    const tot = S.items.filter((c) => S.checked.has(c.key)).reduce((a, c) => a + (S.sizes[c.key] || 0), 0);
    // durante a limpeza o texto do topo diz o que está sendo limpo (o registro fica lá embaixo, fora da vista)
    $("#cltot").textContent = S.running ? (S.step ? `Limpando ${S.step.name} (${S.step.i + 1} de ${S.step.n})…` : "Começando a limpeza…")
      : S.sized ? `Marcados: ${fmt(tot)} para liberar` : "Medindo…";
    $("#clrun").disabled = S.running || S.scanning || !S.checked.size;
    $("#clrun").textContent = S.running ? "Limpando…" : "Limpar marcados";
    $("#dism").disabled = S.dism;
    $("#hib").disabled = S.hib;
    $("#clfill").style.width = S.pct + "%";
    $("#cllog").textContent = S.log;
    $("#cllog").hidden = !S.log;
    $("#cllog").scrollTop = 1e9;
    const ex = S.extras;
    if (ex) $("#hibtxt").textContent = ex.hiber ? `Arquivo de hibernação ocupa ${fmt(ex.hiber)}. Desligar também desativa a inicialização rápida.` : "Hibernação já está desligada.";
  }
  const load = () => {
    if (S.scanning) return;
    S.loading = true; S.sized = false; S.scanning = true; S.sizes = {}; S.cur = ""; S.run++;
    W.start(); busy(1); paint(); api.clean_list(); api.extras_info().then((x) => { S.extras = x; paint(); });
  };
  on("cl:list", (items) => { S.items = items; S.loading = false; S.checked = new Set(items.filter((c) => c.default && (!c.admin || isAdmin())).map((c) => c.key)); paint(); });
  on("cl:size", (d) => { S.sizes[d.key] = d.size; paint(); });
  // cl:progress {done, total, pct, key, name, path, dirs, files, bytes}: item atual e a pasta que o Python está lendo
  on("cl:progress", (d) => {
    if (!S.scanning) return;
    const end = d.done >= d.total;
    W.paint({ pct: d.pct, path: d.path, dirs: d.dirs, files: d.files, bytes: d.bytes,
      verb: end ? "" : "Medindo:", name: end ? "Tudo medido" : d.name, count: end ? `${d.total} de ${d.total} itens` : `Item ${d.done + 1} de ${d.total}` });
    if (d.key !== S.cur) { S.cur = d.key; paintAside(); }
  });
  // cl:sized vem sempre no fim, até se a análise der erro no meio (webapi.clean_list): a tela de espera sempre fecha
  on("cl:sized", () => {
    S.sized = true; S.loading = false; busy(-1);
    const run = S.run;
    setTimeout(() => {
      if (run !== S.run || !S.scanning) return;
      S.scanning = false; W.stop(); paint();
      const sc = $("#clscroll");
      if (sc) { sc.classList.remove("wait-reveal"); void sc.offsetWidth; sc.classList.add("wait-reveal"); }
    }, Math.max(400, MIN_WAIT - W.elapsed()));
  });
  on("cl:step", (d) => { S.pct = Math.round((d.i / d.n) * 100); S.step = d; paint(); });
  on("cl:log", (l) => { S.log += l + "\n"; paint(); });
  on("cl:done", (d) => { S.running = false; S.step = null; S.pct = 100; busy(-1); S.log += `${fmt(d.freed)} liberados.\n`; toast("" + fmt(d.freed) + " liberados"); paint(); });
  on("cl:dism_done", () => { S.dism = false; busy(-1); S.log += "DISM terminou.\n"; paint(); });

  return {
    mount(el) {
      el.innerHTML = head("Limpeza", "Escolha o que limpar. Nada aqui apaga seus documentos, fotos ou senhas.") + `
        <div class="tools"><button class="ghost" id="clre">Analisar de novo</button><span class="muted" id="cltot"></span><span style="flex:1"></span><button class="btn" id="clrun">Limpar marcados</button></div>
        <div class="bar" style="margin:0" id="clbar"><i id="clfill"></i></div>
        <div class="card wait-box" id="clwaitbox" hidden>${W.html("Procurando o que dá para limpar", "Meço cada item: pastas temporárias, caches e a lixeira. Nada é apagado agora.",
          '<div class="wait-aside"><div class="wait-at">O que estou medindo</div><ol class="wait-list" data-w="list"></ol></div>')}</div>
        <div class="scroll" id="clscroll"><div id="cl" style="display:flex;flex-direction:column;gap:10px"></div>
          <h2>Extras para liberar muito espaço <span class="muted">(precisam de administrador)</span></h2>
          <div class="card" style="padding:16px 18px;display:flex;flex-direction:column;gap:12px">
            <div style="display:flex;gap:14px;align-items:center"><button class="ghost" id="hib">Desligar hibernação</button><span class="muted" id="hibtxt"></span></div>
            <div style="display:flex;gap:14px;align-items:center"><button class="ghost" id="dism">Limpar componentes antigos do Windows (DISM)</button><span class="muted">Demora uns minutos e fica parado em 20%/40%… é normal. Não feche.</span></div>
            <div style="display:flex;gap:14px;align-items:center"><button class="ghost" id="cmgr">Abrir Limpeza de Disco do Windows</button><span class="muted">Apaga o Windows.old e instalações antigas.</span></div>
          </div><div class="logbox" id="cllog"></div></div>`;
      $("#clre").onclick = load;
      $("#cl").onclick = (e) => {
        const row = e.target.closest("[data-k]");
        if (!row || S.running) return;                 // a linha toda marca (antes só o quadradinho)
        const c = S.items.find((x) => x.key === row.dataset.k);
        if (c.admin && !isAdmin()) return toast("Esse item precisa de administrador.");
        S.checked.has(c.key) ? S.checked.delete(c.key) : S.checked.add(c.key);
        paint();
      };
      $("#clrun").onclick = async () => {
        const chosen = S.items.filter((c) => S.checked.has(c.key)), warns = chosen.filter((c) => c.warn);
        // uma pergunta só: com aviso, ela já serve de confirmação (antes eram duas janelas seguidas)
        if (warns.length) { if (!await confirmBox({ title: `Limpar ${plural(chosen.length, "item", "itens")}?`, body: warns.map((c) => `${c.name}\n${c.warn}`).join("\n\n") + "\n\nQuer mesmo limpar isso?", ok: "Limpar mesmo assim", danger: true })) return; }
        else if (!await confirmBox({ title: `Limpar ${plural(chosen.length, "item", "itens")}?`, body: "Feche os navegadores antes para limpar mais.", ok: "Limpar" })) return;
        S.running = true; S.pct = 0; S.log = ""; busy(1); paint();
        api.clean_run(chosen.map((c) => c.key));
      };
      const needAdmin = () => { if (isAdmin()) return false; toast("Isso precisa de administrador. Use “Reabrir como administrador”."); return true; };
      $("#hib").onclick = async () => {
        if (needAdmin()) return;
        if (!await confirmBox({ title: "Desligar a hibernação?", body: "Libera o arquivo hiberfil.sys (vários GB), mas desativa hibernar e a inicialização rápida.\n\nPra desfazer: powercfg /h on (como administrador).", ok: "Desligar", danger: true })) return;
        S.hib = true; busy(1); paint();
        try { const ok = await api.hibernate_off(); S.extras = await api.extras_info(); toast(ok ? "Hibernação desligada." : "Não consegui desligar."); }
        finally { S.hib = false; busy(-1); paint(); }
      };
      $("#dism").onclick = async () => {
        if (needAdmin() || S.dism) return;                  // um DISM por vez: o segundo clique abria outro junto
        S.dism = true; S.log += "Iniciando limpeza de componentes… pode levar 10+ minutos, não feche.\n"; busy(1); paint();
        if (!await api.dism_cleanup()) { S.dism = false; busy(-1); S.log += "Não consegui começar o DISM.\n"; paint(); }
      };
      $("#cmgr").onclick = () => api.open_cleanmgr();
      paint();
      if (S.scanning) W.resume();
    },
    show() { if (!S.items.length && !S.loading) load(); },
    unmount() { W.stop(); },
  };
})();
