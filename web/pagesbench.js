// Saúde > Benchmark: mede cada ajuste sem risco ligado e desligado (bench.py) e mostra o que vale a pena.
Pages.bench = (() => {
  let timer = null, seen = "", plan = null;
  const WORD = { melhorou: "Melhorou", piorou: "Piorou", troca: "Mais rápido, mas esquenta mais (ou o contrário)", igual: "Sem diferença", falhou: "Não deu para testar" };
  const ORDER = ["melhorou", "piorou", "troca", "falhou", "igual"];
  const sign = (n, unit) => `${n > 0 ? "+" : ""}${n.toLocaleString("pt-BR")}${unit}`;
  const hours = (min) => min < 90 ? `uns ${min} minutos` : `umas ${(Math.round(min / 30) / 2).toLocaleString("pt-BR")} horas`;

  function row(r, running) {
    // só oferece o botão quando a medição pede o contrário do que está
    const want = r.verdict === "melhorou" ? true : r.verdict === "piorou" ? false : null;
    const nums = r.off ? `velocidade ${sign(r.speed, "%")}${r.temp === null ? "" : ` · temperatura ${sign(r.temp, " °C")}`}${r.on.hot || r.off.hot ? " · passou de 95 °C" : ""} (ligado comparado com desligado)` : "";
    return `<div class="card tv-box"><b>${esc(r.name)}</b><div>${WORD[r.verdict]}</div><div class="muted">${nums}</div>
      ${!running && want !== null && want !== r.on0 ? `<div><button class="btn sm" data-key="${r.key}" data-on="${want ? 1 : 0}">${want ? "Ligar" : "Desligar"} este ajuste</button></div>` : ""}</div>`;
  }

  function body(d) {
    if (!d.admin) return `<div class="card tv-box">O benchmark muda ajustes do Windows. Use “Reabrir como administrador”.</div>`;
    let out = "";
    if (d.running) out += `<div class="card tv-box"><b>${esc(d.now || "Preparando…")}</b><div>${d.done} de ${d.total} ajustes testados.</div>
      <div class="muted">Não use o PC: o que você fizer entra na medição.</div><div><button class="ghost" id="bn-cancel">Cancelar e voltar tudo</button></div></div>`;
    else if (d.phase === "run") out += `<div class="card tv-box"><b>O teste parou no meio</b><div>${d.done} de ${d.total} ajustes testados.</div>
      <div><button class="btn sm" id="bn-resume">Continuar</button> <button class="ghost" id="bn-cancel">Cancelar e voltar tudo</button></div></div>`;
    else {
      const p = plan || { quick: 0, reboot: 0 };
      out += `<div class="card tv-box"><b>Testar os ajustes, um por um</b>
        <div>${p.quick} ajustes sem reiniciar (${hours(p.quick * 4)}) e ${p.reboot} que pedem reiniciar.</div>
        <label><input type="checkbox" id="bn-reboot" checked> Testar também os que pedem reiniciar (o PC reinicia ${p.reboot + 1} vezes)</label>
        <div class="muted">Força o processador, não a placa de vídeo. Cada ajuste volta ao que era. Nada com risco entra.</div>
        <div><button class="btn" id="bn-start" ${plan ? "" : "disabled"}>${plan ? "Começar" : "Lendo os ajustes…"}</button></div></div>`;
    }
    if (d.phase === "error") out += `<div class="card tv-box"><b>O teste parou</b><div>${esc(d.error)}</div></div>`;
    if (d.phase === "cancel") out += `<div class="muted">Teste cancelado. Os ajustes voltaram ao que eram.</div>`;
    if (d.failed.length) out += `<div class="card tv-box"><b>Não voltaram sozinhos</b><div>${d.failed.map(esc).join(", ")}. Confira na tela do ajuste ou use o ponto de restauração.</div></div>`;
    if (d.final_reboot) out += `<div class="card tv-box">Reinicie o PC para o último ajuste voltar de vez.</div>`;
    const list = [...d.results].sort((a, b) => ORDER.indexOf(a.verdict) - ORDER.indexOf(b.verdict));
    return out + list.map((r) => row(r, d.running)).join("");
  }

  function paint(d) {
    if (!d || current !== "bench") return;
    const sig = JSON.stringify([d, plan]);
    if (sig === seen) return;
    seen = sig;
    const keep = $("#bn-reboot") ? $("#bn-reboot").checked : true;
    $("#bn-body").innerHTML = body(d);
    if ($("#bn-reboot")) $("#bn-reboot").checked = keep;
  }

  const load = async () => paint(await api.bench_state());

  async function onClick(e) {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.id === "bn-start") {
      const reboots = $("#bn-reboot").checked;
      const yes = await confirmBox({ title: "Começar o benchmark?", ok: "Começar", danger: true,
        body: `O processador fica no máximo e esquenta. Feche os jogos e não use o PC.\n\nUm ponto de restauração é criado antes.${reboots ? "\n\nO PC vai reiniciar sozinho várias vezes, com 60 segundos de aviso. Programas abertos são fechados sem salvar. Salve e feche tudo agora. Depois de cada reinício, faça o login." : ""}` });
      if (yes) paint(await api.bench_start(reboots));
    } else if (b.id === "bn-cancel") paint(await api.bench_cancel());
    else if (b.id === "bn-resume") paint(await api.bench_resume());
    else if (b.dataset.key) {
      b.disabled = true;
      if (await api.systweak_set(b.dataset.key, b.dataset.on === "1") === false) { b.disabled = false; return toast("Não consegui. Abra como administrador."); }
      toast("Aplicando…");
    }
  }

  on("sys:applied", (d) => {
    if (current === "bench") toast(d.ok ? "Feito. Dá para desfazer na tela do ajuste." : `Não consegui mudar: ${d.msg}`);
  });

  return {
    mount(el) {
      seen = "";
      el.innerHTML = head("Benchmark", "Dá uma nota ao PC e mede cada ajuste ligado e desligado.") + `<div class="tv-body">
        <div id="bn-score"></div><div><button class="btn sm" id="bn-measure">Medir a nota do PC</button></div><div id="bn-body" class="tv-body"></div></div>`;
      $("#bn-body").onclick = onClick;
      const box = $("#bn-score", el);
      const draw = async () => { const s = await api.score_state(); if (box.isConnected) box.innerHTML = Score.card(s, true); };
      $("#bn-measure", el).onclick = async (e) => { e.target.disabled = true; await Score.run(box); if (box.isConnected) { await draw(); e.target.disabled = false; } };
      draw();
    },
    show() {
      load();
      api.bench_plan().then((p) => { plan = p; load(); });
      timer = setInterval(() => !document.hidden && load(), 2000);
    },
    unmount() { clearInterval(timer); },
  };
})();
