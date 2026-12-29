// Benchmarks conhecidos (famous.py): Cinebench R23 + FurMark 2, na aba Saúde > Benchmark.
(() => {
  const orig = Pages.bench.mount;
  let timer = 0;

  const when = (t) => new Date(t * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

  function change(now, before) {
    if (!before) return "";
    const d = (now - before) / before * 100;
    return Math.abs(d) < 3 ? " (igual)" : ` (${d > 0 ? "subiu" : "caiu"} ${Math.abs(d).toFixed(0)}%)`;
  }

  function result(list) {
    const last = list[list.length - 1];
    if (!last) return "";
    const clean = (r) => !(r.noisy || []).length;
    const prev = clean(last) ? list.slice(0, -1).reverse().find((r) => r.stress === last.stress && clean(r)) : null;
    const lines = [
      `Processador (Cinebench R23): ${last.cpu} pontos${change(last.cpu, prev && prev.cpu)}${last.cpu_temp ? ` · até ${Math.round(last.cpu_temp)} °C` : ""}`,
      `Placa de vídeo (FurMark 2): ${last.gpu} pontos${change(last.gpu, prev && prev.gpu)}${last.gpu_temp ? ` · até ${Math.round(last.gpu_temp)} °C` : ""}`];
    if (!clean(last)) lines.push(`Comparação não confiável: ${last.noisy.join(", ")} usou o processador durante o teste. Feche e pontue de novo.`);
    if (last.trial) lines.push(last.trial);
    if (last.stress) {
      lines.push(last.cpu_drop >= 0.05 ? `O processador perdeu ${Math.round(last.cpu_drop * 100)}% da primeira à última volta (${last.cpu_laps.join(", ")}).`
        : `O processador aguentou: ${last.cpu_laps.join(", ")}.`);
      if (last.gpu_drop !== undefined) lines.push(last.gpu_drop_at
        ? `A placa de vídeo começou a cair aos ${Math.round(last.gpu_drop_at / 60 * 10) / 10} min e terminou ${Math.round(last.gpu_drop * 100)}% abaixo do melhor.`
        : "A placa de vídeo aguentou os 10 minutos sem perder desempenho.");
    }
    const found = (last.achados || []).map((f) => `<div class="card tv-box"><b>${esc(f.title)}</b>
      <div class="muted">${esc(f.proof)}</div><div>${esc(f.advice)}</div>
      ${(f.off || []).map((t) => `<div><button class="ghost sm" data-a="try" data-key="${esc(t.key)}">Testar sem “${esc(t.name)}”</button></div>`).join("")}</div>`).join("");
    const blind = (last.missing || []).length ? `<div class="muted">Não consegui medir: ${esc(last.missing.join(", "))}.</div>` : "";
    const verdict = !last.achados ? "" : (found ? `<b>O que está segurando este PC</b>${found}`
      : `<div>Nada de errado apareceu${blind ? " no que consegui medir" : " neste teste"}.</div>`) + blind;
    const past = list.slice(-6, -1).reverse().map((r) => `${when(r.t)}${r.stress ? " estresse" : ""}: ${r.cpu} / ${r.gpu}`).join(" · ");
    return `<div>${lines.map((l) => `<div>${esc(l)}</div>`).join("")}</div>${verdict}
      <div class="muted">Medido em ${when(last.t)}${past ? `. Antes: ${esc(past)}` : ""}</div>`;
  }

  Pages.bench.mount = function (el) {
    orig.call(this, el);
    clearInterval(timer);
    const box = document.createElement("div");
    box.id = "bn-famous";
    $("#bn-body", el).before(box);
    let seen = "";

    const paint = async () => {
      if (!box.isConnected) return clearInterval(timer);
      const s = await api.famous_state().catch(() => null);
      if (!s || !box.isConnected) return;
      const key = JSON.stringify(s);
      if (key === seen) return;
      seen = key;
      const actions = s.running ? `<button class="ghost sm" data-a="cancel">Cancelar</button>`
        : s.installed ? `<button class="btn sm" data-a="quick">Pontuar (uns 5 min)</button> <button class="ghost sm" data-a="stress">Estressar (uns 25 min)</button>`
          : `<button class="btn sm" data-a="install">Baixar os benchmarks</button>`;
      box.innerHTML = `<div class="card tv-box"><b>Cinebench e FurMark</b>
        <div class="muted">${s.running ? `${esc(s.now)}… não use o PC nem feche a janela do teste.` : "Benchmarks conhecidos, para conferir se a pontuação subiu e até onde o PC aguenta."}</div>
        ${s.error ? `<div class="muted">${esc(s.error)}</div>` : ""}${s.trial ? `<div>Em teste, desligado: ${esc(s.trial)}${s.running ? "" : ` <button class="ghost sm" data-a="revert">Ligar de volta</button>`}</div>` : ""}${result(s.history)}<div>${actions}</div></div>`;
    };

    box.onclick = async (e) => {
      const a = e.target.dataset && e.target.dataset.a;
      if (!a) return;
      if (a === "try" || a === "revert") {
        if (a === "try" && !(await confirmBox({ title: "Desligar este ajuste para testar?", ok: "Desligar",
          body: "Depois aperte Pontuar. Se a nota subir ou o PC esfriar, ele fica desligado. Se não, o WebDark liga de novo sozinho." }))) return;
        const r = await (a === "try" ? api.famous_try(e.target.dataset.key) : api.famous_revert());
        toast(r.msg);
        seen = ""; return paint();
      }
      const ask = {
        install: { title: "Baixar os dois benchmarks?", ok: "Baixar e aceitar",
          body: "Pelo winget: Cinebench R23 (262 MB, installer.maxon.net) e FurMark 2 (35 MB, gpumagick.com). São programas de outras empresas; baixar aceita os termos de uso delas." },
        stress: { title: "Estressar o PC?", ok: "Estressar",
          body: "Processador e placa de vídeo ficam no máximo por uns 10 minutos cada. O PC esquenta muito e as ventoinhas sobem. Feche seus jogos e programas, ligue o carregador e deixe a ventilação livre. Dá para cancelar a qualquer hora." },
      }[a];
      if (ask && !(await confirmBox(ask))) return;
      const r = await (a === "install" ? api.famous_install() : a === "cancel" ? api.famous_cancel() : api.famous_start(a === "stress"));
      if (r && r.msg) toast(r.msg);
      seen = ""; paint();
    };
    paint();
    timer = setInterval(() => !document.hidden && paint(), 2000);
  };
})();
