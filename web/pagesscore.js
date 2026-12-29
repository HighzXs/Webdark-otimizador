// Nota do PC (score.py): cartão no topo do Benchmark e do Início. O teste 3D roda aqui, em WebGL.
const Score = (() => {
  let busyRun = false;

  const PARTS = {
    cpu: ["Processador", "MB/s", "Conta pesada em todos os núcleos. Pesa em jogo, exportação e compactação."],
    mem: ["Memória", "MB/s", "Cópia de blocos grandes na RAM. Pesa em jogo e em muitos programas abertos."],
    disk: ["Disco", "MB/s", "Gravação de 256 MB no disco do sistema. Pesa ao instalar, copiar e salvar."],
    gpu: ["3D", "fps", "Cena 3D leve em WebGL. Compara o seu PC com ele mesmo, não com outros jogos."],
  };

  // uma linha por parte: o valor medido, a melhor marca daqui e quanto dela foi alcançado
  function details(s) {
    const rows = Object.entries(PARTS).map(([k, [name, unit, what]]) => {
      const v = s.parts[k], best = (s.best || {})[k];
      const num = (n) => Math.round(n).toLocaleString("pt-BR");
      const value = !v ? "não medido"
        : `${num(v)} ${unit} · ${s.each[k]} pontos${best ? ` · melhor daqui ${num(best)} (agora ${Math.round(100 * v / best)}%)` : ""}`;
      return `<div class="tw-row"><div><div class="nm">${name}</div><div class="ds">${what}</div></div><div class="muted">${value}</div></div>`;
    }).join("");
    const measured = Object.keys(PARTS).filter((k) => s.each[k]);
    const weak = measured.sort((a, b) => s.each[a] - s.each[b])[0];
    const when = s.t ? new Date(s.t * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";
    return `<div class="tw-list">${rows}</div><div class="muted">${weak ? `Parte mais fraca frente à referência: ${PARTS[weak][0]}. ` : ""}${when ? `Medido em ${when}. ` : ""}${s.runs ? `${s.runs} ${s.runs === 1 ? "medição" : "medições"} até agora.` : ""} 1000 pontos = a referência (um notebook i7-9750H com GTX 1650).</div>`;
  }

  function card(s, full) {
    const has = s && s.points;
    const head = has ? (s.percent === null ? `${s.points} pontos` : `${s.percent}% otimizado`) : "Ainda não medido";
    const sub = !has ? "Mede processador, memória, disco e 3D em uns 40 segundos."
      : s.percent === null ? "Para saber o quanto está otimizado, mude algo e meça de novo, ou rode o teste dos ajustes."
        : `${s.points} pontos. 100% = o melhor que este PC já mostrou, sem ajuste bom faltando.`;
    const parts = has && !full ? Object.entries(PARTS).filter(([k]) => s.parts[k]).map(([k, [n]]) => `${n} ${s.each[k]}`).join(" · ") : "";
    return `<div class="card tv-box"><b>Nota do PC: ${head}</b><div class="muted">${esc(sub)}</div>
      ${parts ? `<div class="muted">${esc(parts)}</div>` : ""}${has && full ? details(s) : ""}${s && s.renderer ? `<div class="muted">3D medido em: ${esc(s.renderer)}</div>` : ""}</div>`;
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

// ============================================== CONFIGURAÇÕES: logs para quem vai ajudar (bugreport.py)
(() => {
  const orig = Pages.settings.mount;
  Pages.settings.mount = async function (el) {
    await orig.call(this, el);
    if (!el.isConnected || current !== "settings") return;
    const box = document.createElement("section");
    box.className = "tw-grp";
    box.innerHTML = `<div class="tw-lab"><b>Assistente de IA</b><div class="sum">Mande os registros para quem te ajuda. Ninguém entra no seu PC.</div></div>
      <div class="panel tw-list"><div class="tw-row"><div><div class="nm">Gerar logs para a IA</div>
        <div class="ds">Cria um .zip na Área de Trabalho com dados do PC, erros, benchmark e diagnóstico, incluindo nomes de programas abertos durante o teste. Nada é enviado sozinho.</div></div>
        <button class="btn sm" id="ai-logs">Gerar logs</button></div></div>`;
    $(".scroll .tw-wrap", el).prepend(box);
    $("#ai-logs").onclick = async (e) => {
      e.target.disabled = true;
      const r = await api.bug_report();
      e.target.disabled = false;
      toast(r.ok ? `Pronto: ${r.name} na Área de Trabalho.` : r.msg);
    };
  };
})();
