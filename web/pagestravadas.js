// Saúde > Travadas: o que o PC fazia quando o jogo engasgou, congelou ou desligou (travadas.py).
Pages.travadas = (() => {
  let timer = null;
  const KIND = { engasgo: "Engasgou", congelou: "Congelou", desligou: "Desligou sozinho" };
  const when = (t) => new Date(t * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });

  function paint(d) {
    if (!d || current !== "travadas") return;
    $("#tv-on").classList.toggle("on", d.on);
    $("#tv-now").textContent = !d.on ? "Desligado."
      : d.running ? `Vigiando ${d.running}${d.frames ? ", quadro por quadro" : ", sem ler os quadros"}.`
        : `Esperando um jogo.${d.admin ? "" : " Sem administrador não dá para ler os quadros do jogo."}`;
    $("#tv-top").innerHTML = d.top.length
      ? d.top.map((x) => `<div>${x.count}x ${esc(x.cause)}</div>`).join("")
      : `<div class="muted">Nada registrado ainda. Jogue com o WebDark aberto.</div>`;
    $("#tv-list").innerHTML = d.events.map((e) => `<div class="card">
        <b>${esc(e.cause)}</b>
        <div class="muted">${when(e.t)} · ${esc(e.game || "")} · ${KIND[e.kind] || esc(e.kind)}${e.kind === "desligou" ? "" : ` ${e.ms} ms`}${e.count > 1 ? ` (${e.count} quadros)` : ""}</div>
        <div>${esc(e.detail)}</div></div>`).join("");
  }

  const load = async () => paint(await api.travadas_state());

  return {
    mount(el) {
      el.innerHTML = head("Travadas", "Anota o que o PC fazia quando o jogo engasgou, congelou ou desligou. A causa é a mais provável, não uma certeza.") + `
        <div class="tools"><span class="muted">Vigiar durante o jogo</span><div class="sw" id="tv-on"></div><button class="ghost" id="tv-clear">Limpar</button></div>
        <div class="muted" id="tv-now"></div>
        <div class="card"><b>Causas que mais aparecem (14 dias)</b><div id="tv-top"></div></div>
        <div id="tv-list" style="display:flex;flex-direction:column;gap:8px"></div>`;
      $("#tv-on").onclick = async (e) => paint(await api.travadas_set(!e.target.classList.contains("on")));
      $("#tv-clear").onclick = async () => {
        if (await confirmBox({ title: "Apagar o histórico de travadas?", body: "Os registros não voltam.", ok: "Apagar", danger: true })) paint(await api.travadas_clear());
      };
    },
    show() { load(); timer = setInterval(() => !document.hidden && load(), 5000); },
    unmount() { clearInterval(timer); },
  };
})();
