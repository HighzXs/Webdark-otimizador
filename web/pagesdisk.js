// Armazenamento: miniatura de cada unidade fixa (SSD de 2,5", SSD NVMe M.2, HD de 3,5" ou unidade genérica),
// cheia até a porcentagem usada. Quem usa: a tela põe <div id="diskviz"> e chama DISKVIZ.mount(div); ao sair, DISKVIZ.unmount().
// Dados: api.live().drives (root, total, used, free), relido a cada 10 s enquanto montado;
//        api.drive_kinds() (tipo e modelo por letra; o Python lê uma vez com PowerShell e guarda).
window.DISKVIZ = (() => {
  let host = null, timer = 0, gen = 0, drives = [], kinds = null, kindsP = null;
  const KIND = { NVMe: "SSD NVMe", SSD: "SSD", HDD: "HD", USB: "USB" };

  // números em português: 475,9 GB · 1,82 TB
  const size = (n, dec) => {
    const g = n / 1073741824, f = (v, d) => v.toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
    return g >= 1024 ? f(g / 1024, 2) + " TB" : f(g, dec === undefined ? (g >= 10 ? 0 : 1) : dec) + " GB";
  };
  const letter = (root) => String(root || "").replace(/\\$/, "").toUpperCase();
  const tone = (p) => (p > 97 ? "danger" : p > 90 ? "care" : "");

  // ---- desenhos (viewBox 0 0 100 140). body = contorno (também recorta o nível); top/h = faixa que enche; parts = detalhes
  const SHAPES = {
    // HD de 3,5": prato, eixo, braço de leitura e parafusos
    HDD: { top: 4, h: 132, body: '<rect x="4" y="4" width="92" height="132" rx="6"/>',
      parts: '<circle cx="50" cy="56" r="37"/><circle cx="50" cy="56" r="25"/><circle cx="50" cy="56" r="8"/><circle cx="50" cy="56" r="2.5"/>'
        + '<path d="M73 114 54 71a3.5 3.5 0 0 1 6.4-2.9L80.6 110"/><circle cx="80" cy="113" r="7.5"/><circle cx="80" cy="113" r="2.5"/>'
        + '<circle cx="11" cy="11" r="2.2"/><circle cx="89" cy="11" r="2.2"/><circle cx="11" cy="129" r="2.2"/><circle cx="89" cy="129" r="2.2"/><path d="M14 129h36"/>' },
    // SSD de 2,5": etiqueta e os dois encaixes SATA (dados e energia) na borda de baixo
    SSD: { top: 6, h: 128, body: '<rect x="5" y="6" width="90" height="128" rx="6"/>',
      parts: '<rect x="15" y="17" width="70" height="80" rx="4"/><path d="M25 31h34M25 40h22M25 83h12"/><circle cx="72" cy="83" r="4"/>'
        + '<path d="M19 134v-9h24v9M49 134v-9h33v9"/><path d="M23 129.5h16M53 129.5h25"/>' },
    // SSD NVMe M.2 2280: furo do parafuso em cima, chips de memória, controlador e o conector com o chanfro embaixo
    NVMe: { top: 4, h: 132, body: '<path d="M33 8a4 4 0 0 1 4-4h8a5 5 0 0 0 10 0h8a4 4 0 0 1 4 4v128H57v-7h-4v7H33Z"/>',
      parts: '<rect x="38" y="16" width="24" height="28" rx="2"/><rect x="38" y="50" width="24" height="28" rx="2"/><rect x="40" y="86" width="20" height="20" rx="2"/>'
        + '<path d="M38 112h24"/><path d="M36 125v8M39 125v8M42 125v8M45 125v8M48 125v8M51 125v8M60 125v8M63 125v8"/>' },
    // unidade genérica (USB ou sem leitura): caixa com porta e luz
    USB: { top: 14, h: 120, body: '<rect x="12" y="14" width="76" height="120" rx="12"/>',
      parts: '<rect x="40" y="5" width="20" height="9" rx="2"/><path d="M28 104h44"/><circle cx="50" cy="120" r="2.6"/>' },
  };
  SHAPES[""] = SHAPES.USB;

  function pic(d, k, id) {
    const s = SHAPES[k] || SHAPES.USB;
    return `<svg class="dv-pic" viewBox="0 0 100 140" aria-hidden="true">
      <defs><clipPath id="${id}">${s.body}</clipPath></defs>
      <g class="dv-base">${s.body}</g><g class="dv-parts">${s.parts}</g>
      <g clip-path="url(#${id})"><g class="dv-lvl" data-top="${s.top}" data-h="${s.h}" style="transform:translateY(${s.h}px)">
        <rect class="dv-fill" x="0" y="${s.top}" width="100" height="${s.h}"/><g class="dv-ink">${s.parts}</g></g></g>
      <g class="dv-edge">${s.body}</g></svg>`;
  }

  function card(d, i) {
    const L = letter(d.root), info = (kinds && kinds[L]) || {}, k = kinds ? info.kind || "" : null;
    return `<div class="dv-card" data-root="${esc(d.root)}">
      ${k === null ? '<svg class="dv-pic dv-pending" viewBox="0 0 100 140" aria-hidden="true"><g class="dv-base"><rect x="12" y="14" width="76" height="120" rx="12"/></g></svg>' : pic(d, k, `dv${gen}-${i}`)}
      <div class="dv-info">
        <div class="dv-top"><b>${esc(L)}</b><span>${k === null ? "Lendo o tipo…" : KIND[k] || "Disco"}</span></div>
        <div class="dv-pct"><b data-v="pct"></b><span>%</span></div>
        <div class="dv-use" data-v="use"></div>
        <div class="dv-model" title="${esc(info.model || "")}">${esc(info.model || "")}</div>
      </div></div>`;
  }

  // valores que mudam: texto e altura do nível (a transição do CSS faz o nível subir)
  function values(first) {
    if (!host) return;
    drives.forEach((d) => {
      const el = host.querySelector(`.dv-card[data-root="${CSS.escape(d.root)}"]`);
      if (!el) return;
      const p = d.total ? Math.min(100, (d.used / d.total) * 100) : 0, pr = Math.round(p), L = letter(d.root);
      const k = kinds ? ((kinds[L] || {}).kind || "") : null;
      el.dataset.tone = tone(p);
      el.querySelector("[data-v=pct]").textContent = pr;
      el.querySelector("[data-v=use]").textContent = `${size(d.used, 1)} usados de ${size(d.total, 1)}`;
      el.setAttribute("aria-label", `${L} · ${k === null ? "Disco" : KIND[k] || "Disco"} · ${size(d.used, 1)} usados de ${size(d.total, 1)} · ${pr}%`);
      const lvl = el.querySelector(".dv-lvl");
      if (!lvl) return;
      const h = +lvl.dataset.h;
      if (first) getComputedStyle(lvl).transform;      // grava o nível vazio antes, para a transição mostrar o nível subindo
      lvl.style.transform = `translateY(${(h * (1 - p / 100)).toFixed(2)}px)`;
    });
  }

  function draw() {
    if (!host) return;
    host.innerHTML = drives.length
      ? `<div class="dv-grid" role="list" aria-label="Unidades do PC">${drives.map(card).join("")}</div>`
      : '<div class="dv-grid"><div class="dv-none muted">Não consegui ler as unidades.</div></div>';
    host.querySelectorAll(".dv-card").forEach((c) => c.setAttribute("role", "listitem"));
    values(true);
  }

  async function refresh() {
    if (!host || !host.isConnected) return unmount();
    const my = gen, l = await api.live().catch(() => null);
    if (my !== gen || !l || !Array.isArray(l.drives)) return;
    const same = l.drives.length === drives.length && l.drives.every((d, i) => d.root === drives[i].root);
    drives = l.drives;
    if (same) values(false); else draw();
  }

  async function mount(el) {
    unmount();
    if (!el) return;
    host = el;
    const my = ++gen;
    host.innerHTML = '<div class="dv-grid"><div class="dv-none muted">Lendo as unidades…</div></div>';
    if (!kindsP) kindsP = api.drive_kinds().then((k) => (kinds = k && typeof k === "object" ? k : {}), () => (kinds = {}));
    const l = await api.live().catch(() => null);
    if (my !== gen) return;
    drives = (l && l.drives) || [];
    draw();
    if (!kinds) kindsP.then(() => { if (my === gen) draw(); });
    timer = setInterval(refresh, 10000);
  }

  function unmount() {
    clearInterval(timer);
    timer = 0;
    gen++;
    host = null;
  }

  return { mount, unmount };
})();
