// Telas: Saúde e Desempenho.
const isAdminNow = () => !!(window.INFO && window.INFO.admin);
const needAdmin = () => { if (isAdminNow()) return false; toast("Isso precisa de administrador. Use “Reabrir como administrador”."); return true; };
const LV = { ok: ["", "#c6f24e"], care: ["", "#e5a93b"], bad: ["", "#ef6b78"] };      // [0] não é mais usado: o status é o ponto colorido
const LV_TEXT = { ok: "Saudável", care: "Atenção", bad: "Ruim" };
const PILL = { ok: "ok", care: "care", bad: "danger" };

// ===================================================================== SAÚDE
Pages.health = (() => {
  const S = { disks: null, diag: null, upd: null, updBusy: false, log: "", repairing: false, started: false };
  const REPAIRS = [["sfc", "Verificar arquivos do sistema (SFC)", "Procura arquivos do Windows corrompidos e conserta. Leva de 5 a 15 minutos.", true],
    ["dism", "Reparar a imagem do Windows (DISM)", "Baixa peças boas do Windows Update. Precisa de internet. Rode antes do SFC se ele falhar.", true],
    ["chkdsk", "Verificar o disco (CHKDSK)", "Procura erros no sistema de arquivos sem precisar reiniciar.", true],
    ["dns", "Limpar cache de DNS", "Ajuda quando sites não abrem mesmo com a internet funcionando.", false]];
  const WH = workWait({ id: "hdwait", compact: true, title: "Lendo a saúde dos discos", sub: "Estado SMART, desgaste e erros que o próprio disco registra." });
  const WD = workWait({ id: "dgwait", compact: true, title: "Rodando o diagnóstico", sub: "Espaço livre, reinício pendente, tempo ligado, antivírus e mais." });
  const WU = workWait({ id: "upwait", compact: true, title: "Procurando atualizações e drivers", sub: "Só consulta, não instala nada.",
    slow: "O Windows Update costuma levar de 20 segundos a 1 minuto para responder.",
    steps: [["updates", "Perguntando ao Windows Update"], ["drivers", "Conferindo a idade dos drivers"]] });

  function paint() {
    if (!$("#hd")) return;
    if (S.disks === null) WH.put($("#hd"));
    else $("#hd").innerHTML = !S.disks.length ? '<div class="muted">Não consegui ler os discos. Tente reabrir como administrador.</div>' :
      S.disks.map((d) => `<div class="card set"><span class="pill ${PILL[d.level]}">${LV_TEXT[d.level]}</span><div class="t"><b>${esc(d.name)}</b><div>${esc(d.headline)}</div>
        <div class="muted">${d.details.map(esc).join("  •  ")}</div></div></div>`).join("");
    if (S.diag === null) WD.put($("#dg"));
    else $("#dg").innerHTML = S.diag.map(([lv, t]) => `<div class="diag"><i class="gc-dot" style="background:${LV[lv][1]}"></i><span>${esc(t)}</span></div>`).join("");
    if (S.updBusy) WU.put($("#upd"));
    else $("#upd").innerHTML = !S.upd ? "" : (() => {
      const u = S.upd, rows = [];
      if (u.error) rows.push(["care", "Não consegui consultar o Windows Update: " + u.error]);
      else if (!u.updates.length) rows.push(["ok", "Nenhuma atualização pendente."]);
      else { rows.push(["care", `${u.updates.length} atualização(ões) pendente(s). Instale pelo Windows Update:`]);
        u.updates.forEach((x) => rows.push(["care", `   ${x.Title}  (${x.Driver ? "driver" : "Windows"}, ${fmt(x.Size || 0)}${x.Reboot ? " • pede reinicialização" : ""})`])); }
      if (u.drivers.length) { rows.push(["care", `${plural(u.drivers.length, "driver", "drivers")} com mais de 3 anos (estimativa pela data; procure no site do fabricante):`]);
        u.drivers.forEach((d) => rows.push(["care", `   ${d.DeviceName} — ${d.Manufacturer}, versão ${d.DriverVersion}, de ${d.Date}`])); }
      else if (!u.error) rows.push(["ok", "Nenhum driver de vídeo, rede, áudio ou bluetooth com mais de 3 anos."]);
      return rows.map(([lv, t]) => `<div class="diag" style="white-space:pre-wrap"><i class="gc-dot" style="background:${LV[lv][1]}"></i><span>${esc(t)}</span></div>`).join("");
    })();
    $("#updbtn").disabled = S.updBusy;
    $("#updbtn").textContent = S.updBusy ? "Verificando…" : "Verificar agora";
    $("#rd").disabled = S.diag === null;
    $("#hlog").textContent = S.log;
    $("#hlog").scrollTop = 1e9;
    $$("[data-r]").forEach((b) => (b.disabled = S.repairing));
  }
  // o diagnóstico espera a leitura dos discos terminar (um PowerShell por vez): fica "na fila" até o Python avisar
  on("health:stage", (k) => { if (k === "diag" && S.diag === null) WD.start(); });
  on("health:ustage", (k) => WU.step(k));
  const startScan = () => { WD.start(); WD.set({ note: "Na fila: começa quando a leitura dos discos terminar" }); if (S.disks === null) WH.start(); };
  on("health:disks", (d) => { const first = S.disks === null; S.disks = d; WH.stop(); paint(); if (first) revealList($("#hd")); });
  // erro no meio (webapi._thread manda só "error"): a seção que esperava mostra o erro em vez de girar para sempre
  on("error", (msg) => {
    if (!S.started) return;
    const line = [["care", "Não consegui terminar: " + msg]];
    if (S.diag === null) { S.diag = line; busy(-1); WD.stop(); if (S.disks === null) { S.disks = []; WH.stop(); } }
    if (S.updBusy) { S.updBusy = false; busy(-1); WU.stop(); S.upd = { error: msg, updates: [], drivers: [] }; }
    if (current === "health") paint();                // "error" não tem dono: só desenha com a aba aberta
  });
  on("health:diag", (d) => { if (S.diag === null) busy(-1); S.diag = d; WD.stop(); paint(); revealList($("#dg")); });
  on("health:upd", (u) => { if (S.updBusy) busy(-1); S.upd = u; S.updBusy = false; WU.stop(); paint(); revealList($("#upd")); });
  on("health:log", (l) => { S.log += l + "\n"; paint(); });
  on("health:repair_done", () => { S.repairing = false; busy(-1); S.log += "Terminou.\n\n"; paint(); });

  return {
    mount(el) {
      el.innerHTML = head("Saúde", "Veja se o disco está bom, ache problemas no Windows e conserte.") + `<div class="scroll">
        <h2>Saúde do disco</h2><div id="hd" style="display:flex;flex-direction:column;gap:10px"></div>
        <h2>Diagnóstico geral <button class="ghost" id="rd" style="margin-left:10px;padding:5px 12px">Rodar de novo</button></h2><div class="card" style="padding:12px 16px" id="dg"></div>
        <h2>Atualizações e drivers <span class="muted">(só avisa, não instala nada)</span></h2>
        <div><button class="ghost" id="updbtn">Verificar agora</button></div><div class="card" style="padding:10px 14px" id="upd" hidden></div>
        <h2>Consertar o Windows <span class="muted">(a maioria precisa de administrador)</span></h2>
        ${REPAIRS.map(([k, t, d]) => `<div class="card set"><button class="ghost" data-r="${k}" style="min-width:300px;text-align:left">${t}</button><span class="muted">${d}</span></div>`).join("")}
        <div class="logbox" id="hlog"></div></div>`;
      $("#rd").onclick = () => { if (S.diag === null) return; S.diag = null; startScan(); busy(1); paint(); api.health_scan(); };
      $("#updbtn").onclick = () => { if (S.updBusy) return; S.updBusy = true; WU.start(); $("#upd").hidden = false; busy(1); paint(); api.updates_check(); };
      $$("[data-r]").forEach((b) => (b.onclick = async () => {
        const [k, title, , adm] = REPAIRS.find((r) => r[0] === b.dataset.r);
        if (adm && needAdmin()) return;
        S.repairing = true; S.log += `${title}… não feche o programa.\n`; busy(1); paint();
        if (!await api.repair(k)) { S.repairing = false; busy(-1); S.log += "Não consegui começar. Tente como administrador.\n\n"; paint(); }
      }));
      $("#upd").hidden = !S.upd && !S.updBusy;
      paint();
    },
    show() { if (!S.started) { S.started = true; startScan(); busy(1); paint(); api.health_scan(); } },
  };
})();

// ============================================================ ENERGIA E CLOCK (tela Sistema)
Pages.power = (() => {
  const S = { plans: null, battery: false, clock: null, live: null, timer: null };
  const QUICK = [["ultimate", "Desempenho máximo"], ["high", "Alto desempenho"], ["balanced", "Equilibrado"], ["saver", "Economia"]];
  const MIN = { "5 min": 5, "10 min": 10, "15 min": 15, "30 min": 30, "1 hora": 60, Nunca: 0 };
  const sw = (on, attr) => `<div class="sw ${on ? "on" : ""}" ${attr}></div>`;

  function paintPower() {
    const box = $("#plans");
    if (!box) return;
    box.innerHTML = !S.plans ? '<div class="muted">Lendo os planos de energia…</div>'
      : !S.plans.length ? '<div class="muted">Não consegui ler os planos de energia do Windows.</div>' : S.plans.map((p) => `<div class="card set" style="padding:10px 16px"><b class="t">${esc(p.name)}</b>
      ${p.active ? '<span class="pill ok">Ativo</span>' : `<button class="mini" data-guid="${esc(p.guid)}">Ativar</button>`}</div>`).join("");
    $("#phint").textContent = S.battery ? "Notebook: use Equilibrado na bateria. Alto desempenho gasta bateria rápido." : "PC de mesa: Alto desempenho não gasta bateria e deixa o PC mais ágil.";
  }
  function paintClock() {
    const c = S.clock;
    if (!$("#cpuname")) return;                    // "#clk" também existe na aba Temperatura; "#cpuname" é só desta tela
    $("#clk").hidden = !c;
    if (!c) return;
    $("#cpuname").textContent = `${c.name}  •  clock base ${c.base} MHz  •  ${c.threads} threads`;
    $("#livetxt").textContent = S.live ? `${(S.live.mhz / 1000).toFixed(2).replace(".", ",")} GHz   •   CPU em uso ${Math.round(S.live.util)}%` : "—";
    $("#mxl").textContent = `Clock máximo: ${$("#mx").value}%`;
    $("#mnl").textContent = `Clock mínimo: ${$("#mn").value}%`;
  }
  // power_info pode voltar vazio (powercfg falhou): mostra o aviso em vez de quebrar
  const plans = () => api.power_info().then((r) => { S.plans = r ? r.plans : []; if (r) S.battery = r.battery; paintPower(); });
  const loadAll = () => { plans(); api.clock_info(); };
  const presetsHtml = () => Object.keys(S.clock.presets).map((n) => `<button class="ghost" data-p="${esc(n)}">${esc(n)}</button>`).join("");
  // o nome do preset vem do Python com emoji ("⚖ Normal"): acha pelo texto
  const presetKey = (word) => Object.keys(S.clock.presets).find((n) => n.includes(word));
  on("perf:clock", (c) => {
    S.clock = c; paintClock();
    if (!$("#mx")) return;                          // perf também é de Armazenamento: lá só guarda o estado
    const s = c.snap;
    if (s.max !== null) { $("#mx").value = Math.max(20, s.max); $("#mn").value = s.min !== null ? s.min : 5; }
    $("#bst").innerHTML = Object.keys(c.boost_modes).map((k) => `<option>${esc(k)}</option>`).join("");
    const inv = Object.entries(c.boost_modes).find(([, v]) => v === s.boost);
    $("#bst").value = inv ? inv[0] : "Normal";
    $("#bstrow").hidden = s.boost === null;
    $("#frq").value = !s.freq ? "0" : String(s.freq);
    if (s.freq && ![...$("#frq").options].some((o) => o.value === String(s.freq))) $("#frq").add(new Option(s.freq + " MHz", String(s.freq)), null), $("#frq").value = String(s.freq);
    $("#frqrow").hidden = s.freq === null;
    if (!$("#presets").children.length) $("#presets").innerHTML = presetsHtml();
    paintClock();
  });

  function clockApply(mn, mx, boost, mhz) {
    const c = S.clock, snap = c.snap;
    api.clock_apply(mn, mx, snap.boost === null ? null : boost, snap.freq === null ? null : mhz);
    toast("Clock aplicado no plano ativo");
  }

  return {
    mount(el) {
      el.innerHTML = head("Energia e clock", "Plano de energia, tempos de tela e o clock da CPU. Vale para o plano ativo.") + `<div class="scroll">
        <h2>Plano de energia</h2><div class="muted" id="phint"></div>
        <div class="tools">${QUICK.map(([k, t]) => `<button class="ghost" data-q="${k}">${t}</button>`).join("")}</div>
        <div id="plans" style="display:flex;flex-direction:column;gap:6px"></div>
        <div class="card set"><span>Tela desliga após</span><select id="tmon">${Object.keys(MIN).map((k) => `<option ${k === "10 min" ? "selected" : ""}>${k}</option>`).join("")}</select>
          <span>PC dorme após</span><select id="tslp">${Object.keys(MIN).map((k) => `<option ${k === "30 min" ? "selected" : ""}>${k}</option>`).join("")}</select>
          <span style="flex:1"></span><button class="btn" id="tapply">Aplicar</button></div>

        <div id="clk" hidden><h2>Controle de clock da CPU</h2><div class="muted" id="cpuname"></div>
          <div style="font-size:22px;font-weight:700;margin:4px 0" id="livetxt">—</div>
          <div class="tools" id="presets"></div>
          <div class="card" style="padding:14px 18px;display:flex;flex-direction:column;gap:12px">
            <div class="set" style="padding:0"><span id="mxl" style="width:200px"></span><input type="range" id="mx" min="20" max="100" value="100" style="flex:1;width:auto"></div>
            <div class="set" style="padding:0"><span id="mnl" style="width:200px"></span><input type="range" id="mn" min="0" max="100" value="5" style="flex:1;width:auto"></div>
            <div class="set" style="padding:0" id="bstrow"><span style="width:200px">Turbo</span><select id="bst"></select></div>
            <div class="set" style="padding:0" id="frqrow"><span style="width:200px">Limite de frequência</span><select id="frq"><option value="0">Sem limite</option>
              ${[1500, 2000, 2500, 3000, 3500, 4000].map((m) => `<option value="${m}">${m} MHz</option>`).join("")}</select></div>
            <div><button class="btn" id="capply">Aplicar no plano ativo</button> <button class="ghost" id="creset">Voltar ao padrão</button></div>
          </div>
          <div class="muted">Máximo abaixo de 100% desliga o turbo: a CPU fica mais fria e silenciosa, mas mais lenta. Vale pro plano ativo. Alguns notebooks ignoram.</div></div>

</div>`;

      // um plano por vez: dois cliques seguidos criavam/ativavam planos ao mesmo tempo
      $$("[data-q]").forEach((b) => (b.onclick = async () => {
        if (S.switching) return;
        S.switching = true; $$("[data-q]").forEach((x) => (x.disabled = true)); busy(1);
        try { const ok = await api.power_quick(b.dataset.q); toast(ok ? `Plano ${b.textContent} ativado.` : "Seu PC não aceita esse plano de energia."); await plans(); }
        finally { S.switching = false; busy(-1); $$("[data-q]").forEach((x) => (x.disabled = false)); }
      }));
      $("#plans").onclick = async (e) => {
        const g = e.target.dataset.guid;
        if (!g || S.switching) return;
        S.switching = true; e.target.disabled = true; busy(1);
        try { await api.power_set(g); await plans(); } finally { S.switching = false; busy(-1); }
      };
      $("#tapply").onclick = async () => { await api.power_timeouts(MIN[$("#tmon").value], MIN[$("#tslp").value]); toast("Tempos aplicados no plano ativo."); };


      // clock
      const sync = (src) => { const mx = $("#mx"), mn = $("#mn"); if (+mn.value > +mx.value) { if (src === "mx") mn.value = mx.value; else mx.value = mn.value; } paintClock(); };
      $("#mx").oninput = () => sync("mx"); $("#mn").oninput = () => sync("mn");
      const apply = () => clockApply(+$("#mn").value, +$("#mx").value, S.clock.boost_modes[$("#bst").value], +$("#frq").value);
      $("#capply").onclick = apply;
      const preset = (name) => { const [mn, mx, boost, mhz] = S.clock.presets[name]; $("#mn").value = mn; $("#mx").value = mx;
        $("#bst").value = Object.entries(S.clock.boost_modes).find(([, v]) => v === boost)[0]; $("#frq").value = String(mhz); paintClock(); clockApply(mn, mx, boost, mhz); };
      $("#creset").onclick = () => { const k = S.clock && presetKey("Normal"); if (k) preset(k); };
      $("#clk").addEventListener("click", (e) => { if (e.target.dataset.p) preset(e.target.dataset.p); });
      paintPower();
      if (S.clock) { $("#clk").hidden = false; $("#presets").innerHTML = presetsHtml(); paintClock(); }
    },
    show() {
      loadAll();
      const tickLive = () => { if (S.clock) api.clock_live().then((r) => { S.live = r; paintClock(); }); };
      S.timer = setInterval(tickLive, 3000);
    },
    unmount() { clearInterval(S.timer); },
  };
})();
