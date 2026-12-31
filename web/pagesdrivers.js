// Aba Drivers (Limpeza): pacotes de driver antigos e instaladores que sobraram (drivers.py). Só lista; apaga o que
// for marcado, depois de confirmar. As linhas vêm do Python com um id, e é só o id que volta para apagar.
SpaceTabs.drv = (() => {
  const S = { items: null, admin: true, checked: new Set(), scanning: false, deleting: false };
  const KIND = { driver: "Pacote antigo", folder: "Pasta de instalador", file: "Instalador baixado" };
  const W = workWait({ id: "drvwait", title: "Procurando drivers antigos", rows: 5,
    sub: "Pacotes repetidos no Windows, pastas de instalador e instaladores em Downloads. Só listo.",
    slow: "O Windows demora para listar os pacotes: pode levar um minuto ou dois.",
    steps: [["list", "Perguntando ao Windows pelos pacotes de driver"], ["size", "Medindo os pacotes antigos"],
      ["folders", "Olhando as pastas de instalador"], ["files", "Procurando instaladores em Downloads"]] });
  const D = workWait({ id: "drvdelwait", title: "Apagando os itens marcados", compact: true });
  const bar = () => (S.deleting ? D : W);
  function paint() {
    const box = $("#drvl");
    if (!box) return;
    const items = S.items || [];
    if (S.scanning || S.deleting) bar().put(box);
    else if (!S.items) box.innerHTML = '<div class="empty">Clique em “Procurar”. Só listo: nada é apagado sozinho.</div>';
    else if (!items.length) box.innerHTML = '<div class="empty">Nenhum driver antigo nem instalador sobrando.</div>';
    else box.innerHTML = items.map((r) => `<div class="row" data-id="${r.id}" style="--cols:44px 140px 1fr 100px 100px">
        <div class="cb ${S.checked.has(r.id) ? "on" : ""}" data-a="check"></div><div class="muted">${KIND[r.kind]}</div>
        <div style="min-width:0"><div class="name">${esc(r.name)}</div><div class="why">${esc(r.detail)}</div></div>
        <div class="size">${r.size ? fmt(r.size) : "–"}</div><div class="acts"><button class="mini" data-a="show">Mostrar</button></div></div>`).join("");
    const chosen = items.filter((r) => S.checked.has(r.id)), del = $("#drvdel");
    del.hidden = !chosen.length;
    del.disabled = S.deleting;
    del.textContent = S.deleting ? "Apagando…" : `Apagar ${chosen.length} marcado(s) (${fmt(chosen.reduce((a, r) => a + r.size, 0))})`;
    $("#drvgo").disabled = S.scanning || S.deleting;
    $("#drvinfo").textContent = S.items && !S.scanning ? `${items.length} item(ns) • ${fmt(items.reduce((a, r) => a + r.size, 0))}`
      + (S.admin ? "" : " • abra como administrador para ver os pacotes do Windows") : "";
  }
  on("drv:progress", (d) => {
    const count = d.total ? `${d.done + 1} de ${d.total}` : "", pct = d.total ? (d.done * 100) / d.total : null;
    if (d.stage !== "delete") W.step(d.stage);
    (d.stage === "delete" ? D : W).set({ count, pct, note: d.name ? pathTail(d.name) : "" });
  });
  on("drv:done", (d) => {
    S.items = d.items; S.admin = d.admin; S.checked.clear(); if (S.scanning) busy(-1); S.scanning = false; W.stop(); paint(); revealList($("#drvl"));
  });
  on("drv:deleted", (d) => {
    if (S.deleting) busy(-1);
    S.deleting = false; D.stop();
    const gone = new Set(d.done);
    S.items = (S.items || []).filter((r) => !gone.has(r.id)); S.checked.clear(); paint();
    toast(d.failed.length ? `${d.done.length} apagado(s), ${d.failed.length} não saíram: ${d.failed[0]}` : `${d.done.length} apagado(s)`);
  });
  async function remove() {
    const chosen = (S.items || []).filter((r) => S.checked.has(r.id)), has = (k) => chosen.some((r) => r.kind === k);
    const warn = [has("driver") ? "Pacote de driver apagado não volta: o “Reverter driver” do Windows deixa de oferecer essa versão." : "",
      has("folder") ? "As pastas de instalador são apagadas de vez, sem passar pela lixeira." : "",
      has("file") ? "Os arquivos de Downloads vão para a lixeira: o espaço só libera quando você esvaziar." : ""];
    if (!await confirmBox({ title: `Apagar ${chosen.length} item(ns)?`, body: warn.filter(Boolean).join("\n\n"), ok: "Apagar", danger: true })) return;
    S.deleting = true; D.start(); busy(1); paint();
    api.drv_delete(chosen.map((r) => r.id));
  }
  return {
    mount(el) {
      el.innerHTML = `<div class="card bar2"><button class="btn" id="drvgo">Procurar</button><span class="muted" id="drvinfo" style="flex:1;align-self:center"></span>
        <button class="btn red" id="drvdel" hidden></button></div>
        <div class="card" style="flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden"><div class="list" id="drvl"></div></div>`;
      $("#drvgo").onclick = () => { if (S.scanning || S.deleting) return; S.scanning = true; W.start(); busy(1); paint(); api.drv_scan(); };
      $("#drvdel").onclick = remove;
      $("#drvl").onclick = (e) => {
        const row = e.target.closest(".row");
        if (!row || S.deleting) return;
        const r = S.items.find((x) => x.id === +row.dataset.id);
        if (e.target.dataset.a === "show") return api.reveal(r.path);
        S.checked.has(r.id) ? S.checked.delete(r.id) : S.checked.add(r.id);
        paint();
      };
      paint();
    },
  };
})();
