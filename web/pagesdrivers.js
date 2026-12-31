// Aba Drivers (Limpeza): pacotes de driver antigos e instaladores que sobraram (drivers.py). Só lista e mostra a pasta.
SpaceTabs.drv = (() => {
  const S = { items: null, admin: true, scanning: false };
  const KIND = { driver: "Pacote antigo", folder: "Pasta de instalador", file: "Instalador baixado" };
  function paint() {
    const box = $("#drvl");
    if (!box) return;
    const items = S.items || [];
    if (S.scanning) box.innerHTML = '<div class="empty">Procurando drivers antigos… pode levar um minuto.</div>';
    else if (!S.items) box.innerHTML = '<div class="empty">Clique em “Procurar”. Só listo: nada é apagado.</div>';
    else if (!items.length) box.innerHTML = '<div class="empty">Nenhum driver antigo nem instalador sobrando.</div>';
    else box.innerHTML = items.map((r, i) => `<div class="row" data-i="${i}" style="--cols:150px 1fr 100px 100px">
        <div class="muted">${KIND[r.kind]}</div><div style="min-width:0"><div class="name">${esc(r.name)}</div><div class="why">${esc(r.detail)}</div></div>
        <div class="size">${r.size ? fmt(r.size) : "–"}</div><div class="acts"><button class="mini">Mostrar</button></div></div>`).join("");
    $("#drvgo").disabled = S.scanning;
    $("#drvinfo").textContent = S.items && !S.scanning ? `${items.length} item(ns) • ${fmt(items.reduce((a, r) => a + r.size, 0))}`
      + (S.admin ? "" : " • abra como administrador para ver os pacotes do Windows") : "";
  }
  on("drv:done", (d) => { S.items = d.items; S.admin = d.admin; if (S.scanning) busy(-1); S.scanning = false; paint(); });
  return {
    mount(el) {
      el.innerHTML = `<div class="card bar2"><button class="btn" id="drvgo">Procurar</button><span class="muted" id="drvinfo" style="flex:1;align-self:center"></span></div>
        <div class="card" style="flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden"><div class="list" id="drvl"></div></div>`;
      $("#drvgo").onclick = () => { if (S.scanning) return; S.scanning = true; busy(1); paint(); api.drv_scan(); };
      $("#drvl").onclick = (e) => {
        const row = e.target.closest(".row");
        if (row && e.target.closest("button")) api.reveal(S.items[+row.dataset.i].path);
      };
      paint();
    },
  };
})();
