// Nota do PC (score.py): cartão no topo do Benchmark e do Início. O teste 3D roda aqui, em WebGL.
const Score = (() => {
  let busyRun = false;

  function card(s) {
    const has = s && s.points;
    const head = has ? (s.percent === null ? `${s.points} pontos` : `${s.percent}% otimizado`) : "Ainda não medido";
    const sub = !has ? "Mede processador, memória, disco e 3D em uns 40 segundos."
      : s.percent === null ? "Para saber o quanto está otimizado, mude algo e meça de novo, ou rode o teste dos ajustes."
        : `${s.points} pontos. 100% = o melhor que este PC já mostrou, sem ajuste bom faltando.`;
    const parts = has ? Object.entries({ cpu: "Processador", mem: "Memória", disk: "Disco", gpu: "3D" })
      .filter(([k]) => s.parts[k]).map(([k, n]) => `${n} ${s.each[k]}`).join(" · ") : "";
    return `<div class="card tv-box"><b>Nota do PC: ${head}</b><div class="muted">${esc(sub)}</div>
      ${parts ? `<div class="muted">${esc(parts)}</div>` : ""}${s && s.renderer ? `<div class="muted">3D medido em: ${esc(s.renderer)}</div>` : ""}</div>`;
  }

  // roda o teste inteiro (o 3D abre uma janela à parte); devolve a nota nova
  async function run(box) {
    if (busyRun) return null;
    busyRun = true;
    try {
      box.innerHTML = `<div class="card tv-box"><b id="sc-now">Começando…</b><div class="muted">Não use o PC. No fim abre uma janela com a cena 3D por uns 10 segundos.</div></div>`;
      const label = $("#sc-now", box);
      let st = await api.score_start();
      while (st && st.running && box.isConnected) {
        label.textContent = `Medindo: ${st.now}`;
        await new Promise((res) => setTimeout(res, 700));
        st = await api.score_state();
      }
      if (!st || st.running) return null;
      if (st.error) { toast(st.error); return null; }
      return await api.score_finish();
    } finally { busyRun = false; }
  }

  return { card, run };
})();

// ============================================== CONFIGURAÇÕES: modo game, voltar tudo e o próprio app
(() => {
  const orig = Pages.settings.mount;
  const row = (name, desc, control) => `<div class="tw-row"><div><div class="nm">${name}</div><div class="ds">${desc}</div></div>${control}</div>`;
  const group = (title, sum, rows) => `<section class="tw-grp"><div class="tw-lab"><b>${title}</b><div class="sum">${sum}</div></div><div class="panel tw-list">${rows}</div></section>`;
  const btn = (id, text, off) => `<button class="ghost sm" id="${id}" ${off ? "disabled" : ""}>${text}</button>`;

  Pages.settings.mount = async function (el) {
    orig.call(this, el);
    const wrap = $(".scroll .tw-wrap", el);
    const app = (await api.app_state().catch(() => null)) || { installed: false, beta: false };
    const gm = await api.gm_state().catch(() => null);
    if (!el.isConnected || current !== "settings") return;
    const no = app.beta || !app.installed, why = no ? " Só no WebDark instalado." : "";
    const box = document.createElement("div");
    box.style.display = "contents";
    box.innerHTML = group("Modo game", "Mais memória para o jogo sem cortar chamada nem música.",
      row("Ligar o Modo game", "Quando um jogo abre, o que não está em uso sai da frente. Desligar devolve tudo.",
        `<div class="sw ${gm && gm.on ? "on" : ""}" id="st-gm" role="switch" tabindex="0" aria-label="Modo game"></div>`)
      + row("Escolher o que fecha", "Perfis e regra de cada programa.", btn("st-gmopen", "Abrir")))
      + group("Voltar atrás", "Desfaz o que o WebDark mudou.",
        row("Voltar todas as configurações", "Desliga os ajustes e devolve os serviços que o WebDark mudou. O que já era assim antes dele fica.", btn("st-undo", "Voltar tudo")))
      + group("O programa", "Conserte ou remova o WebDark.",
        row("Reparar", "Refaz os atalhos, o registro e o abrir com o Windows." + why, btn("st-repair", "Reparar", no))
        + row("Reinstalar", "Baixa a versão mais nova de novo e troca o programa. Suas configurações ficam." + why, btn("st-reinstall", "Reinstalar", no))
        + row("Desinstalar", "Remove o WebDark. Os ajustes ligados continuam: volte tudo antes, se quiser." + why, btn("st-uninstall", "Desinstalar", no)));
    wrap.prepend(box);

    $("#st-gm").onclick = async () => {
      const sw = $("#st-gm"), want = !sw.classList.contains("on");
      await api.gm_set(want);
      sw.classList.toggle("on", want);
      toast(want ? "Modo game ligado." : "Modo game desligado.");
    };
    $("#st-gmopen").onclick = () => go("gamemode");
    $("#st-undo").onclick = async () => {
      const names = await api.undo_list();
      if (!names.length) return toast("Não há nada que o WebDark tenha mudado para voltar.");
      const yes = await confirmBox({ title: `Voltar ${names.length} ${names.length === 1 ? "configuração" : "configurações"}?`, ok: "Voltar tudo", danger: true,
        bodyHtml: `<p>Cada uma volta ao que era antes do WebDark. Algumas só valem depois de reiniciar.</p><p class="muted">${names.map(esc).join(" · ")}</p>` });
      if (!yes) return;
      const b = $("#st-undo"); b.disabled = true; b.textContent = "Voltando…"; busy(1);
      const r = await api.undo_all();
      busy(-1); b.disabled = false; b.textContent = "Voltar tudo";
      if (r.busy) return toast("Espere o que está rodando terminar.");
      toast(r.failed.length ? `${r.done.length} voltaram. Não voltaram: ${r.failed.join(", ")}. Abra como administrador e tente de novo.` : `${r.done.length} voltaram. Reinicie o PC para terminar.`);
    };
    const act = async (id, call, ask) => {
      if (ask && !(await confirmBox(ask))) return;
      const b = $(id); b.disabled = true; busy(1);
      const r = await call();
      busy(-1); b.disabled = false;
      toast(r.msg);
    };
    $("#st-repair").onclick = () => act("#st-repair", api.app_repair);
    $("#st-reinstall").onclick = () => act("#st-reinstall", api.app_reinstall, { title: "Reinstalar o WebDark?", body: "Baixa de novo, fecha e abre o programa.", ok: "Reinstalar" });
    $("#st-uninstall").onclick = () => act("#st-uninstall", api.app_uninstall, { title: "Desinstalar o WebDark?", body: "O programa fecha e a desinstalação começa.", ok: "Desinstalar", danger: true });
  };
})();

// ============================================== CONFIGURAÇÕES: assistente de IA (suporte.py, só na beta)
(() => {
  const orig = Pages.settings.mount;
  Pages.settings.mount = async function (el) {
    await orig.call(this, el);
    const s = await api.support_state().catch(() => null);
    if (!s || !s.available || !el.isConnected || current !== "settings") return;
    const row = (name, desc, control) => `<div class="tw-row"><div><div class="nm">${name}</div><div class="ds">${desc}</div></div><div class="su-ctl">${control}</div></div>`;
    const input = (id, value, hint) => `<input type="text" id="${id}" value="${esc(value)}" placeholder="${hint}" autocomplete="off" spellcheck="false">`;
    const box = document.createElement("section");
    box.className = "tw-grp";
    box.innerHTML = `<div class="tw-lab"><b>Assistente de IA</b><div class="sum">Deixa quem te ajuda, junto com a IA, mexer neste PC pela rede ZeroTier.</div></div>
      <div class="panel tw-list">
        ${row("Chamar o assistente", "Cole o código que a pessoa te mandou. Abre uma janela que explica o que será liberado. Desliga sozinho em 8 horas.",
          `${input("su-code", "", "Cole o código")} <button class="btn sm" id="su-on">Ligar</button>`)}
        ${row("Desligar o acesso", "Fecha tudo na hora.", `<button class="ghost sm" id="su-off">Desligar</button>`)}
        ${row("Sou eu que vou ajudar", "Gera o seu código, para mandar a quem precisa. Confira o ID da rede e o seu IP no ZeroTier.",
          `${input("su-net", s.net, "ID da rede")} ${input("su-ip", s.ip, "Seu IP")} <button class="ghost sm" id="su-make">Copiar meu código</button>`)}
      </div>`;
    $(".scroll .tw-wrap", el).prepend(box);
    const say = async (p) => { const r = await p; toast(r.msg); return r; };
    $("#su-on").onclick = () => say(api.support_start($("#su-code").value));
    $("#su-off").onclick = () => say(api.support_stop());
    $("#su-make").onclick = async () => {
      const r = await say(api.support_code($("#su-ip").value, $("#su-net").value));
      if (!r.code) return;
      const field = $("#su-code");
      field.value = r.code;                         // fica à vista, caso a cópia falhe
      field.select();
      navigator.clipboard.writeText(r.code).then(() => toast("Código copiado.")).catch(() => {});
    };
  };
})();
