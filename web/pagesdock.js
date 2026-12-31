// Tela Dock (beta): a Lumina, uma dock e uma barra do topo no estilo do macOS, vem dentro do WebDark e é ligado aqui.
// O programa em si é um .exe à parte (Rust); quem instala, liga, desliga, atualiza e muda as opções é o Python (dock.py,
// Api.dock_*). Nada liga sozinho: o usuário clica em "Instalar e ligar". Cada resposta do Python traz o estado novo
// (`state`), que a tela redesenha. Mudar uma opção fecha e abre o dock de novo (ele só lê as opções ao abrir).
Pages.dock = (() => {
  const D = { st: null, busy: false, timer: null };
  const alive = () => current === "dock" && $("#dk-body");

  const pill = (s) => !s.installed ? (s.foreign ? '<span class="pill care">Já instalada, fora do WebDark</span>' : '<span class="pill na">Não instalada</span>')
    : s.running ? '<span class="pill ok">Ligada</span>' : '<span class="pill care">Desligada</span>';

  function statusRow(s) {
    const btns = [];
    if (!s.installed && s.foreign) btns.push('<button class="btn sm" data-a="adopt">Usar a do WebDark</button>');
    else if (!s.installed) btns.push('<button class="btn sm" data-a="install">Instalar e ligar</button>');
    else {
      btns.push(s.running ? '<button class="ghost sm" data-a="off">Desligar</button>' : '<button class="btn sm" data-a="on">Ligar</button>');
      if (s.outdated) btns.push('<button class="ghost sm" data-a="update">Trocar pela do WebDark</button>');
      btns.push('<button class="ghost sm" data-a="check">Procurar atualização</button>');
    }
    const found = !s.installed && s.foreign ? `Achei uma dock que você já usa em ${esc(s.foreign.replace(/[\\/][^\\/]*$/, ""))}. O WebDark pode passar a cuidar dela, com os seus ajustes e apps fixados.` : "";
    const note = s.outdated ? "A dock instalada é diferente da que veio neste WebDark. Trocar mantém as suas opções." : "";
    return `<div class="tw-row"><div><div class="nm">Lumina <span class="tag q">Beta</span> ${pill(s)}</div>
      <div class="ds">Uma dock e uma barra do topo no estilo do macOS, com animações a 60 quadros ao abrir e minimizar janelas.
      É um programa à parte que o WebDark leva junto, atualiza sozinho e que ainda está em teste.${note ? ` ${esc(note)}` : ""}${found ? ` ${found}` : ""}</div></div>
      <div class="tools">${btns.join("")}</div></div>`;
  }

  function optionRows(s) {
    const rows = [];
    rows.push(`<div class="tw-row"><div><div class="nm">Abrir com o Windows</div>
      <div class="ds">A dock liga sozinha quando você entra no Windows.</div></div>
      <div class="sw ${s.autostart ? "on" : ""}" data-k="autostart" role="switch" aria-checked="${s.autostart}" tabindex="0"></div></div>`);
    for (const o of s.opts) {
      rows.push(`<div class="tw-row"><div><div class="nm">${esc(o.label)}</div><div class="ds">${esc(o.desc)}</div></div>
        <div class="sw ${o.on ? "on" : ""}" data-k="${esc(o.key)}" role="switch" aria-checked="${o.on}" tabindex="0"></div></div>`);
      if (o.key === "enabled") {
        rows.push(`<div class="tw-row"><div><div class="nm">Efeito de minimizar</div><div class="ds">Como a janela some até o ícone.</div></div>
          <select id="dk-effect" ${o.on ? "" : "disabled"}>${s.effects.map(([id, nm]) => `<option value="${esc(id)}" ${id === s.effect ? "selected" : ""}>${esc(nm)}</option>`).join("")}</select></div>`);
      }
    }
    return rows.join("");
  }

  function paint() {
    const box = $("#dk-body");
    if (!box) return;
    const s = D.st;
    if (!s) { box.innerHTML = '<div class="panel"><div class="rc-empty"><span>Lendo…</span></div></div>'; return; }
    if (!s.available) {
      box.innerHTML = '<div class="panel"><div class="rc-empty"><span>Esta versão do WebDark veio sem o dock. Baixe a versão mais nova na faixa do topo ou em Configurações.</span></div></div>';
      return;
    }
    const warn = !s.installed && !s.foreign ? `<div class="tw-row"><div><div class="nm">Antes de ligar</div>
      <div class="ds">A dock e a barra do topo ficam no lugar da barra de tarefas do Windows. Para voltar, é só desligar aqui, ou clicar com o
      botão direito na dock e escolher Sair. Nada é instalado fora da sua pasta de usuário e não precisa de administrador.
      ${s.win11 ? "" : "Ela foi feita para o Windows 11. No Windows 10 pode funcionar, sem garantia."}</div></div></div>` : "";
    const transp = s.transparency_off ? `<div class="tw-row"><div><div class="nm">Transparência do Windows desligada</div>
      <div class="ds">Com os efeitos de transparência desligados (o ajuste “Desligar efeitos de transparência”, em Sistema), o vidro da dock fica
      sem desfoque. Desfaça esse ajuste para ela ficar como no macOS.</div></div><button class="ghost sm" data-a="system">Ver em Sistema</button></div>` : "";
    const opts = s.installed ? `<section class="tw-grp"><div class="tw-lab"><b>Ajustes</b>
        <div class="sum">Mudar um ajuste fecha a dock e abre de novo, por um instante.</div></div>
        <div class="panel tw-list">${optionRows(s)}</div></section>
      <section class="tw-grp"><div class="tw-lab"><b>Remover</b></div>
        <div class="panel tw-list"><div class="tw-row"><div><div class="nm">Tirar a dock deste PC</div>
          <div class="ds">Fecha, tira da inicialização e apaga o programa. Os seus ajustes e apps fixados ficam guardados para uma volta.</div></div>
          <button class="ghost sm" data-a="remove">Remover</button></div></div></section>` : "";
    box.innerHTML = `<section class="tw-grp"><div class="tw-lab"><b>Dock</b><div class="sum">Beta: pode mudar ou dar problema.</div></div>
        <div class="panel tw-list">${statusRow(s)}${warn}${transp}</div></section>${opts}
      <div class="muted" style="font-size:13px">Lumina é baseada no <strong>ArcDockWin</strong> de claudsondouglas (licença MIT).</div>`;
  }

  async function refresh() {
    if (D.busy || document.hidden || !alive()) return;
    try {
      const st = await api.dock_state();
      if (!alive() || D.busy) return;
      D.st = st;
      paint();
    } catch (e) { /* a próxima volta tenta de novo */ }
  }

  // uma chamada que muda o dock: mostra "ocupado", aplica o estado que o Python devolve e avisa o resultado
  async function run(call, okMsg) {
    if (D.busy) return;
    D.busy = true; busy(1);
    try {
      const r = await call();
      if (r && r.state) D.st = r.state;
      toast((r && r.msg) || okMsg || "Pronto.");
    } catch (e) {
      toast("Não consegui falar com o programa.");
    } finally { D.busy = false; busy(-1); if (alive()) paint(); }
  }

  async function checkUpdate() {
    if (D.busy) return;
    D.busy = true; busy(1);
    let r;
    try { r = await api.dock_check(); } catch (e) { r = { msg: "Não consegui procurar." }; }
    D.busy = false; busy(-1);
    if (!r.new) return toast(r.msg);
    if (await confirmBox({ title: r.msg, body: "Baixo do GitHub, confiro o arquivo e troco. A dock fecha e abre de novo, e os seus ajustes ficam.", ok: "Atualizar" }))
      run(() => api.dock_upgrade());
  }

  async function onClick(e) {
    const sw = e.target.closest(".sw[data-k]");
    if (sw) {
      if (sw.classList.contains("busy") || D.busy) return;
      const k = sw.dataset.k, on = !sw.classList.contains("on");
      sw.classList.toggle("on", on);
      return run(() => api.dock_set({ [k]: on }), "Pronto.");
    }
    const b = e.target.closest("[data-a]");
    if (!b) return;
    const a = b.dataset.a;
    if (a === "install") {
      const ok = await confirmBox({ title: "Ligar a dock (beta)?",
        body: "A dock e a barra do topo vão aparecer no lugar da barra de tarefas do Windows. É uma versão em teste. Dá para desligar nesta tela a qualquer hora, e a barra do Windows volta.",
        ok: "Instalar e ligar" });
      if (ok) run(() => api.dock_install());
    } else if (a === "adopt") {
      const ok = await confirmBox({ title: "Usar a dock do WebDark?",
        body: "O dock que está aberto fecha, o do WebDark é copiado para a pasta padrão e abre de novo, com os seus ajustes e apps fixados. O programa antigo não é apagado.",
        ok: "Trocar" });
      if (ok) run(() => api.dock_adopt());
    } else if (a === "on") run(() => api.dock_power(true));
    else if (a === "off") run(() => api.dock_power(false));
    else if (a === "system") go("system");
    else if (a === "check") checkUpdate();
    else if (a === "update") {
      const ok = await confirmBox({ title: "Trocar a dock pela do WebDark?",
        body: "A dock instalada é substituída pela que veio neste WebDark. Se você compilou a sua, ela é trocada. Os seus ajustes ficam.", ok: "Trocar" });
      if (ok) run(() => api.dock_update());
    }
    else if (a === "remove") {
      const ok = await confirmBox({ title: "Tirar a dock deste PC?",
        body: "O dock fecha, deixa de abrir com o Windows e o programa é apagado. Os seus ajustes e apps fixados ficam guardados.", ok: "Remover", danger: true });
      if (ok) run(() => api.dock_remove());
    }
  }

  return {
    mount(el) {
      el.innerHTML = `${head("Dock", "Dock e barra do topo no estilo do macOS, com animações fluidas. Em teste.")}
        <div class="scroll"><div class="tw-wrap" id="dk-body"></div></div>`;
      el.onclick = onClick;
      el.onchange = (e) => { if (e.target.id === "dk-effect") run(() => api.dock_set({ effect: e.target.value }), "Pronto."); };
      el.onkeydown = (e) => { if ((e.key === " " || e.key === "Enter") && e.target.matches && e.target.matches(".sw[data-k]")) { e.preventDefault(); e.target.click(); } };
      D.st = null; D.busy = false;
      paint();
      refresh();
      clearInterval(D.timer);
      D.timer = setInterval(refresh, 5000);          // o dock pode ser fechado por ele mesmo (Sair no menu dele)
    },
    unmount() { clearInterval(D.timer); D.timer = null; },
  };
})();
