// Tela Modo game: quando um jogo abre, os apps que não estão na tela ficam só com a parte que importa (a chamada,
// a música) e o resto sai da RAM. Quem decide e mexe é o Python (Api.gm_*); esta tela mostra o estado e as regras.
// Dados: gm_state() a cada 2 s só enquanto a tela está aberta, mais os eventos gm:state (estado novo) e gm:toast (aviso).
// Regra por app: "auto" (Automático), "keep" (Não mexer), "freeze" (Congelar tudo). gm_preview() simula sem mudar nada.
// O congelar na mão (mem_freeze / mem_unfreeze) veio da tela Memória. Nada muda no sistema sem um clique.
// Estilo em web/gamemode.css (classes gm-*).
Pages.gamemode = (() => {
  // st: último gm_state. prev: último gm_preview (prevAt = quando). open: apps com detalhes abertos. gen: sobe a cada
  // resposta nova; uma leitura que saiu antes dela chega velha e é descartada.
  const S = { st: null, err: false, prev: null, prevAt: 0, plan: false, planBusy: false, open: new Set(), fresh: null, closed: false,
    timer: null, inflight: false, gen: 0, html: {}, games: false };
  const alive = () => current === "gamemode";

  const BROWSERS = new Set(["chrome", "msedge", "opera", "brave", "firefox"]);
  // o mesmo aviso de mem.GROUPS: o que para quando o app inteiro congela
  const WARN = { chrome: "abas e downloads param", msedge: "abas e downloads param", opera: "abas e downloads param",
    brave: "abas e downloads param", firefox: "abas e downloads param", discord: "você sai do chat de voz e não recebe mensagens",
    spotify: "a música para" };
  const NOFREEZE = new Set(["steam"]);                   // o overlay do jogo usa o Steam
  const RULES = [["auto", "Automático"], ["keep", "Não mexer"], ["freeze", "Congelar tudo"]];
  const RULE_NAME = Object.fromEntries(RULES);
  const MINUTES = [15, 30, 60, 120];

  // ---- formatos
  const dec = (v) => v.toFixed(1).replace(".", ",");
  const mbParts = (n) => { n = Math.max(0, +n || 0); return n >= 1024 ? [dec(n / 1024), "GB"] : [String(Math.round(n)), "MB"]; };
  const mb = (n) => mbParts(n).join(" ");
  const nowS = () => Date.now() / 1000;
  const hhmm = (t) => new Date(t * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  const ago = (since) => {
    const m = Math.floor((nowS() - since) / 60);
    if (m < 1) return "agora há pouco";
    return m < 60 ? `há ${m} min` : `há ${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
  };
  const minsLeft = (until) => Math.max(1, Math.ceil((until - nowS()) / 60));
  const pl = (n, one, many) => `${n} ${n === 1 ? one : many}`;
  const warnOf = (a) => a.warn || WARN[a.id] || "o app para por completo";
  const canFreeze = (a) => !NOFREEZE.has(a.id);

  // ---- partes de um app (papel do processo). Os nomes de papel vêm do Python; um papel novo aparece com o nome cru.
  const ROLE = { main: "Principal", voice: "Voz", media: "Som", gpu: "GPU", "gpu-process": "GPU", network: "Rede", audio: "Áudio",
    storage: "Armazenamento", utility: "Serviço auxiliar", crashpad: "Relatório de erros", cdm: "Vídeo protegido (DRM)",
    extension: "Extensões", video_capture: "Captura de vídeo", tab: "Abas" };
  const ORDER = ["voice", "media", "main", "renderer", "tab", "extension", "gpu", "gpu-process", "cdm", "audio", "network", "storage",
    "video_capture", "utility", "crashpad"];
  const rank = (r) => { const i = ORDER.indexOf(r); return i < 0 ? 99 : i; };
  const roleName = (r, id) => (r === "renderer" ? (BROWSERS.has(id) ? "Abas" : "Interface")
    : ROLE[r] || (r ? r.charAt(0).toUpperCase() + r.slice(1).replace(/[-_]/g, " ") : "Outro"));
  // processos agrupados por papel e situação: { role, v, n, mb }
  function byRole(procs, key) {
    const m = new Map();
    for (const p of procs || []) {
      const k = p.role + "|" + p[key];
      const g = m.get(k) || { role: p.role, v: p[key], n: 0, mb: 0 };
      g.n++; g.mb += +p.mb || 0;
      m.set(k, g);
    }
    return [...m.values()].sort((a, b) => rank(a.role) - rank(b.role) || b.mb - a.mb);
  }
  const STATE = { kept: ["Mantido", "kept"], light: ["Aliviado", "light"], suspended: ["Pausado", "susp"] };
  const ACTION = { keep: ["Fica", "kept"], light: ["Alivia", "light"], suspend: ["Pausa", "susp"] };

  // ---- ícones pequenos no mesmo traço do ICON (core.js)
  const GI = {
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"/>',
    note: '<path d="M9 18V5.5l10-2V16"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/>',
    screen: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M9 20h6M12 16v4"/>',
  };
  const gi = (k) => `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${GI[k]}</svg>`;

  const apps = () => (S.st && S.st.apps) || [];
  const running = () => apps().filter((a) => a.running || a.frozen_until);
  const closedApps = () => apps().filter((a) => !a.running && !a.frozen_until);
  const findApp = (id) => apps().find((a) => a.id === id);

  // ---- ler e guardar o estado
  function set(d) {
    if (!d || !Array.isArray(d.apps)) return;
    S.st = d; S.err = false; S.gen++;
    if (alive()) paint();
  }
  async function refresh() {
    if (S.inflight) return;
    S.inflight = true;
    const gen = S.gen;
    try {
      const d = await api.gm_state();
      if (gen !== S.gen) return;                         // chegou estado mais novo enquanto esta leitura andava
      if (d) set(d); else if (!S.st) { S.err = true; if (alive()) paint(); }
    } catch (e) {
      console.error("gm_state", e);
      if (!S.st) { S.err = true; if (alive()) paint(); }
    } finally { S.inflight = false; }
  }
  on("gm:state", set);
  on("gm:toast", (d) => d && d.msg && toast("" + d.msg));
  const act = async (fn) => { busy(1); try { return await fn(); } catch (e) { console.error(e); return null; } finally { busy(-1); } };
  const ok = (r) => { if (r && r.ok === false) { toast("" + r.msg); return false; } return !!r; };

  // ---- desenhar: cada bloco só troca o HTML quando ele mudou (a leitura a cada 2 s não pisca nem tira o foco)
  function put(el, html) {
    if (!el || S.html[el.id] === html) return false;
    S.html[el.id] = html;
    el.innerHTML = html;
    return true;
  }
  function focusKey() {
    const a = document.activeElement;
    return a && a.dataset && a.dataset.f && $("#gm") && $("#gm").contains(a) ? a.dataset.f : null;
  }
  function refocus(f) {
    if (!f) return;
    const el = $(`#gm [data-f="${CSS.escape(f)}"]`);
    if (el && document.activeElement !== el) el.focus({ preventScroll: true });
  }
  function paint() {
    if (!$("#gm")) return;
    const f = focusKey();
    paintHero(); paintProfiles(); paintExtras(); paintPlan(); paintApps(); paintLog();
    refocus(f);
  }

  // ---- topo: situação, interruptor, RAM liberada
  function status(st) {
    if (!st.on) return { cls: "off", t: "Desligado", s: "" };
    if (st.active && st.game) return { cls: "game", t: `Jogo detectado: ${esc(st.game.name)}`, s: ago(st.game.since) };
    return { cls: "wait", t: "Esperando um jogo", s: "" };
  }
  function paintHero() {
    const box = $("#gmhero");
    if (!box) return;
    const st = S.st;
    if (!st) {
      put(box, S.err ? `<div class="gm-hinfo"><div class="gm-st off"><i></i><b>Não consegui ler o Modo game</b></div>
        <p class="gm-ln">Feche e abra esta tela de novo. Se continuar, reinicie o WebDark.</p></div>`
        : '<div class="gm-hinfo"><div class="gm-st"><i></i><b>Lendo os apps abertos…</b></div><div class="gm-sk"></div><div class="gm-sk short"></div></div>');
      return;
    }
    const s = status(st);
    const run = running().filter((a) => a.running);
    const est = run.filter((a) => a.rule === "auto").reduce((n, a) => n + (+a.freeable_mb || 0), 0);
    const [num, unit] = mbParts(st.freed_mb);
    const off = run.filter((a) => !a.on_screen).length;
    const meta = [];
    if (run.length) meta.push(`${pl(run.length, "app aberto", "apps abertos")}, ${off} fora da tela`);
    run.filter((a) => a.audio === "call").forEach((a) => meta.push(`${esc(a.label)} em chamada`));
    run.filter((a) => a.audio === "playing").forEach((a) => meta.push(`${esc(a.label)} tocando`));
    if (st.power) meta.push(`Energia: ${esc(st.power)}`);
    if (st.lean) meta.push("WebDark em repouso");
    if (st.wifi) meta.push("Wi-Fi sem varredura");
    if ((st.calm || []).length) meta.push(`${pl(st.calm.length, "app pesado segurado", "apps pesados segurados")}`);
    const live = st.active && st.game;
    const sub = live ? (st.freed_mb > 0 ? "Os apps voltam ao normal quando o jogo fecha." : "Esperando uns segundos antes de mexer, para o jogo terminar de abrir.")
      : est > 0 ? `Se um jogo abrisse agora: cerca de ${mb(est)}.` : "Nada mexido agora.";
    put(box, `<div class="gm-hinfo">
        <div class="gm-st ${s.cls}"><i></i><b>${s.t}</b>${s.s ? `<span>${s.s}</span>` : ""}</div>
        <div class="gm-k">RAM liberada agora</div>
        <div class="gm-n ${st.freed_mb > 0 ? "on" : ""}"><strong>${num}</strong><span>${unit}</span></div>
        <div class="gm-nsub">${sub}</div>
      </div>
      <div class="gm-hdesc">
        <p class="gm-ln">Quando um jogo abre, os apps que não estão na sua tela ficam só com a parte que você usa (a chamada, a música) e o resto sai da RAM. Cada app volta ao normal quando o jogo fecha ou quando você abre ele.</p>
        ${meta.length || !st.admin ? `<div class="gm-meta">${meta.map((m) => `<span>${m}</span>`).join("")}${st.admin ? "" : '<span class="care">Sem administrador: apps abertos como administrador ficam de fora</span>'}</div>` : ""}
      </div>
      <div class="gm-hact">
        <div class="gm-auto">
          <div class="t" id="gmautolbl"><b>Ligar sozinho quando um jogo abrir</b><span>${st.on ? "Ligado. Confere a cada 4 segundos se um jogo abriu." : "Desligado. Nada é mexido sozinho."}</span></div>
          <button class="sw gm-sw ${st.on ? "on" : ""}" id="gmsw" data-f="sw" role="switch" aria-checked="${st.on}" aria-labelledby="gmautolbl"></button>
        </div>
        <button class="ghost" id="gmprev" data-f="prev" ${S.planBusy ? "disabled" : ""}>${S.planBusy ? "Simulando…" : "Ver o que aconteceria agora"}</button>
      </div>`);
  }

  // ---- extras durante o jogo (gamemode.OPTS): energia de jogo, WebDark em repouso, Wi-Fi sem picos e segurar apps pesados
  const EXTRAS = [
    ["power", "Energia de jogo", "Plano de desempenho só enquanto o jogo está aberto. No PC de mesa, Alto desempenho; no notebook, o modo Melhor desempenho do Windows. Volta ao seu plano quando o jogo fecha.",
      (st) => st.power ? `Agora: ${esc(st.power)}.` : ""],
    ["lean", "WebDark em repouso", "Enquanto você joga, a tela do WebDark para de se atualizar e solta a memória. Escondido na bandeja, fica suspenso, sem usar o processador. Volta na hora quando você abre ele.",
      (st) => st.lean ? "Em repouso agora." : ""],
    ["wifi", "Wi-Fi sem picos", "No Wi-Fi, o Windows procura outras redes de tempos em tempos e o ping dá picos nessa hora. Enquanto o jogo está aberto, essa procura para. Volta sozinho quando o jogo fecha ou a rede cai. No cabo não muda nada.",
      (st) => st.wifi ? "Ligado agora." : ""],
    ["calm", "Segurar apps pesados", "Um programa fora do jogo que fica usando muito processador (acima de 15% de um núcleo por duas leituras) passa para prioridade abaixo do normal até o jogo fechar. Ele continua rodando. Nunca mexe no Windows, antivírus, anti-cheat, quem está tocando som nem nos apps acima.",
      (st) => (st.calm || []).length ? `Segurando agora: ${(st.calm || []).slice(0, 4).map(esc).join(", ")}.` : ""],
    ["updates", "Pausar o Windows Update", "Para o Windows Update, o BITS e a Otimização de Entrega enquanto o jogo roda e liga de novo no fim. Precisa de administrador.",
      () => ""],
    ["sync", "Fechar a sincronização", "Fecha o OneDrive e o Dropbox. O que esperava envio sobe quando eles reabrirem.", () => ""],
    ["updaters", "Pausar atualizadores", "Os atualizadores do Google, Edge, Adobe e Java ficam pausados até o jogo fechar.", () => ""],
    ["indexer", "Pausar a busca do Windows", "Para o indexador de arquivos e o SysMain. A busca do menu Iniciar fica mais lenta até o jogo fechar. Precisa de administrador.",
      () => ""],
    ["spooler", "Pausar a impressora", "Para o serviço de impressão, só com a fila vazia. Precisa de administrador.", () => ""],
    ["phone", "Fechar Vincular ao Celular e Widgets", "Fecha os dois. Avisos do celular não chegam até você abrir de novo.", () => ""],
    ["chat", "Fechar apps de conversa", "Teams, WhatsApp, Telegram, Skype e Zoom, quando não estão em chamada nem na tela. Salve o que estiver escrevendo.",
      () => ""],
  ];
  function paintExtras() {
    const box = $("#gmext");
    if (!box || !S.st) return;
    if (S.st.profile !== "custom") return put(box, "");     // perfil pronto: nada para marcar
    const st = S.st, o = st.opts || {};
    put(box, EXTRAS.map(([k, t, d, now]) => {
      const v = o[k] !== false, n = now(st);
      return `<div class="gm-auto gm-x">
        <div class="t" id="gmx-${k}"><b>${t}</b><span>${d}${n ? `<em>${n}</em>` : ""}</span></div>
        <button class="sw gm-sw ${v ? "on" : ""}" data-x="${k}" data-f="x-${k}" role="switch" aria-checked="${v}" aria-labelledby="gmx-${k}"></button>
      </div>`;
    }).join(""));
  }
  async function toggleExtra(k) {
    const st = S.st;
    if (!st) return;
    const want = (st.opts || {})[k] === false;
    const d = await act(() => api.gm_opt(k, want));
    if (!d) return toast("Não consegui mudar essa opção.");
    set(d);
  }

  async function toggleAuto() {
    const st = S.st;
    if (!st) return;
    const want = !st.on;
    if (want) {
      const fr = running().filter((a) => a.rule === "freeze");
      if (fr.length && !await confirmBox({ title: "Ligar o Modo game?", danger: true, ok: "Ligar",
        body: `Estes apps estão em Congelar tudo e vão parar inteiros durante os jogos:\n\n${fr.map((a) => `${a.label}: ${warnOf(a)}.`).join("\n")}\n\nSe não quiser perder a chamada ou a música, deixe eles no Automático.` })) return;
    }
    const was = st.active;
    const d = await act(() => api.gm_set(want));
    if (!d) return toast("Não consegui mudar o Modo game.");
    set(d);
    toast(want ? "Modo game ligado. Ele age sozinho quando um jogo abrir." : was ? "Modo game desligado. Devolvi tudo o que ele tinha mudado." : "Modo game desligado.");
  }

  // ---- simulação: "se um jogo abrisse agora"
  async function loadPreview(show) {
    if (S.planBusy) return;
    S.planBusy = true;
    if (show) { S.plan = true; paint(); }
    try {
      const d = await act(() => api.gm_preview());
      if (d && Array.isArray(d.apps)) { S.prev = d; S.prevAt = Date.now(); }
      else if (show) toast("Não consegui simular agora.");
    } finally { S.planBusy = false; }
    if (alive()) paint();
    if (show) { const p = $("#gmplan"); if (p) p.scrollIntoView({ behavior: "smooth", block: "nearest" }); }
  }
  // "Principal 73 MB, GPU 119 MB": partes juntadas por papel
  const partsTxt = (groups, id) => groups.map((g) => `<span class="pt">${esc(roleName(g.role, id))}${g.n > 1 ? ` (${g.n})` : ""} <b>${mb(g.mb)}</b></span>`).join('<i class="sep"></i>');
  function paintPlan() {
    const box = $("#gmplan");
    if (!box) return;
    box.hidden = !S.plan;
    if (!S.plan) return put(box, "");
    const d = S.prev;
    if (!d) return put(box, `<div class="gm-ph"><div><b>Se um jogo abrisse agora</b><div class="muted">Simulando com os apps abertos…</div></div></div><div class="gm-pl"><div class="gm-sk tall"></div><div class="gm-sk tall"></div></div>`);
    const list = d.apps || [];
    const total = list.reduce((n, a) => n + (+a.gain_mb || 0), 0);
    const when = new Date(S.prevAt).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    const body = !list.length ? '<div class="gm-none">Nenhum dos apps que o Modo game conhece está aberto agora.</div>'
      : `<div class="gm-pl">${list.map((a) => {
        const lines = ["suspend", "light", "keep"].map((k) => {
          const gs = byRole((a.plan || []).filter((p) => p.action === k), "action");
          return gs.length ? `<div class="ln"><span class="gm-k2 ${ACTION[k][1]}"><i></i>${ACTION[k][0]}</span><span class="v">${partsTxt(gs, a.id)}</span></div>` : "";
        }).join("");
        return `<div class="gm-pa"><div class="hd"><b>${esc(a.label)}</b><span class="${a.gain_mb > 0 ? "gain" : "zero"}">${a.gain_mb > 0 ? "libera ~" + mb(a.gain_mb) : "não muda"}</span></div>
          ${a.why ? `<div class="gm-why">${esc(a.why)}</div>` : ""}<div class="lns">${lines}</div></div>`;
      }).join("")}</div>`;
    put(box, `<div class="gm-ph"><div><b>${S.st && S.st.active ? "O plano para os apps como estão agora" : "Se um jogo abrisse agora"}</b>
        <div class="muted">Simulação das ${when}: nada foi mudado. ${total > 0 ? `Liberaria cerca de <b>${mb(total)}</b>.` : "Não liberaria nada agora."}</div></div>
        <div class="gm-phb"><button class="ghost sm" data-a="replan" data-f="replan" ${S.planBusy ? "disabled" : ""}>${ICON("refresh")}Simular de novo</button>
        <button class="ghost sm" data-a="noplan" data-f="noplan">Fechar</button></div></div>
      ${body}
      <div class="gm-leg"><span><i class="susp"></i>Pausa: para até você voltar ao app ou o jogo fechar, e sai da RAM</span><span><i class="light"></i>Alivia: continua rodando, com menos RAM</span><span><i class="kept"></i>Fica: não é tocado</span></div>`);
  }

  // ---- lista de apps
  function why(a) {
    if (a.frozen_until) return `Congelado na mão: ${warnOf(a)}. Volta sozinho às ${hhmm(a.frozen_until)}.`;
    if (a.id === "steam") return "Nunca mexo no Steam: o overlay do jogo depende dele.";
    if (a.rule === "keep") return "Você escolheu não mexer: fica como está durante os jogos.";
    if (a.rule === "freeze") return `Durante um jogo, com o app fora da tela, ele para inteiro: ${warnOf(a)}.`;
    if (a.audio === "call") return "Em chamada: a parte da voz continua igual. A janela e a GPU ficam mais leves.";
    if (a.audio === "playing") return BROWSERS.has(a.id) ? "Tocando som: as abas só ficam mais leves, nada pausa."
      : "Tocando: a música continua. A interface pausa e o resto fica mais leve.";
    if (BROWSERS.has(a.id)) return "Nenhuma aba pausa, para não derrubar chamada nem transmissão: só ficam mais leves.";
    return "Fora da tela: a interface pausa e o que fica rodando por trás fica mais leve.";
  }
  const PILL = { light: ["ok", "Aliviado"], partial: ["ok", "Parte pausada"], frozen: ["care", "Congelado"] };
  function seg(a) {
    return `<div class="gm-seg" role="radiogroup" aria-label="Durante um jogo: ${esc(a.label)}">${RULES.map(([k, label]) => {
      const dis = k === "freeze" && !canFreeze(a);
      return `<button role="radio" aria-checked="${a.rule === k}" class="${a.rule === k ? "on" : ""} ${k === "freeze" ? "fz" : ""}" data-rule="${k}" data-f="rule:${a.id}:${k}"
        ${dis ? 'disabled title="O overlay do jogo usa o Steam: não dá para congelar"' : ""}>${label}</button>`;
    }).join("")}</div>`;
  }
  function rowMain(a) {
    const open = S.open.has(a.id);
    const pill = a.frozen_until ? `<span class="pill care">Congelado, volta em ${minsLeft(a.frozen_until)} min</span>`
      : PILL[a.state] ? `<span class="pill ${PILL[a.state][0]}">${PILL[a.state][1]}</span>` : "";
    const tags = [a.on_screen ? `<span class="gm-tag on">${gi("screen")}Na tela</span>` : '<span class="gm-tag">Fora da tela</span>',
      a.audio === "call" ? `<span class="gm-tag au">${gi("mic")}Em chamada</span>` : "",
      a.audio === "playing" ? `<span class="gm-tag au">${gi("note")}Tocando</span>` : "",
      `<span class="gm-n2">${pl((a.procs || []).length, "processo", "processos")}</span>`].join("");
    const est = a.rule === "auto" && a.state === "idle" && !a.frozen_until && a.freeable_mb > 0 ? `libera ~${mb(a.freeable_mb)}` : "";
    return `<div class="gm-main">
        <div class="gm-who"><div class="nm"><span class="lb">${esc(a.label)}</span>${pill}${a.frozen_until ? `<button class="link gm-unf" data-a="unfreeze" data-f="unf:${a.id}">Descongelar</button>` : ""}</div>
          <div class="sub">${tags}</div></div>
        <div class="gm-ram"><b>${mb(a.ram_mb)}</b><span>${est}</span></div>
        ${seg(a)}
        <button class="gm-open ${open ? "on" : ""}" data-a="open" data-f="open:${a.id}" aria-expanded="${open}" title="${open ? "Esconder" : "Ver"} as partes do app">${ICON("chev")}<span>Detalhes</span></button>
      </div>`;
  }
  function rowDetail(a) {
    // com jogo aberto: o que está aplicado agora. Sem jogo: o plano da simulação, se já tiver uma (abrir os detalhes pede uma).
    const st = S.st;
    const wantPlan = !st.active && !a.frozen_until && a.running;
    const planApp = wantPlan && S.prev && (S.prev.apps || []).find((x) => x.id === a.id);
    const usePlan = !!planApp;
    const groups = usePlan ? byRole(planApp.plan, "action") : byRole(a.procs, "state");
    const lab = (g) => (usePlan ? ACTION[g.v] : STATE[g.v]) || [g.v, "kept"];
    const colHead = usePlan ? "Se um jogo abrir agora" : st.active || a.frozen_until ? "Agora" : "Agora (sem jogo, nada mexido)";
    const rows = wantPlan && !planApp && S.planBusy ? '<div class="gm-sk line"></div><div class="gm-sk line"></div><div class="gm-sk line"></div>'
      : groups.length ? groups.map((g) => `<div class="gm-pr"><span class="nm">${esc(roleName(g.role, a.id))}</span><span class="n">${g.n}</span>
        <span class="mb">${mb(g.mb)}</span><span class="gm-k2 ${lab(g)[1]}"><i></i>${lab(g)[0]}</span></div>`).join("")
      : '<div class="gm-none">Nenhum processo aberto.</div>';
    let foot;
    if (a.frozen_until) {
      foot = `<div class="gm-foot"><span class="muted">Congelado na mão até as ${hhmm(a.frozen_until)} (${minsLeft(a.frozen_until)} min). Ou volta quando você fechar o WebDark.</span>
        <button class="btn sm" data-a="unfreeze" data-f="unf2:${a.id}">Descongelar</button></div>`;
    } else if (!canFreeze(a)) {
      foot = '<div class="gm-foot"><span class="muted">O Steam não dá para congelar: o overlay do jogo depende dele.</span></div>';
    } else if (a.running) {
      foot = `<div class="gm-foot"><span class="muted">Congelar na mão para o app inteiro por um tempo, mesmo sem jogo: ${esc(warnOf(a))}.</span>
        <button class="ghost sm" data-a="fnow" data-f="fnow:${a.id}">Congelar agora…</button></div>`;
    } else foot = "";
    return `<div class="gm-det ${S.fresh === a.id ? "in" : ""}">
        <p class="gm-why">${esc(why(a))}</p>
        <div class="gm-prs"><div class="gm-pr hd"><span>Parte do app</span><span>Processos</span><span>RAM</span><span>${wantPlan && !planApp && S.planBusy ? "Simulando…" : colHead}</span></div>${rows}</div>
        ${foot}</div>`;
  }
  function closedRow(a) {
    return `<div class="gm-main slim"><div class="gm-who"><div class="nm"><span class="lb">${esc(a.label)}</span><span class="gm-n2">Fechado</span></div></div>
      <div class="gm-ram"></div>${seg(a)}<span></span></div>`;
  }
  function paintApps() {
    const box = $("#gmrows"), tools = $("#gmsectools");
    if (!box) return;
    if (!S.st) {
      put(box, S.err ? "" : '<div class="gm-sk row"></div><div class="gm-sk row"></div><div class="gm-sk row"></div>');
      return;
    }
    const run = running(), cl = closedApps();
    put(tools, run.some((a) => a.frozen_until) ? '<button class="ghost sm" data-a="unfreezeall" data-f="unfall">Descongelar tudo</button>' : "");
    // a lista é refeita só quando entra ou sai um app; cada linha troca sozinha quando muda
    const ids = run.map((a) => a.id).join(",") + "|" + cl.map((a) => a.id).join(",") + "|" + S.closed;
    if (box.dataset.ids !== ids) {
      box.dataset.ids = ids;
      Object.keys(S.html).filter((k) => k.startsWith("gmr-")).forEach((k) => delete S.html[k]);
      box.innerHTML = (run.length ? run.map((a) => `<div class="gm-app" data-row="${a.id}" id="gmr-${a.id}"></div>`).join("")
        : '<div class="gm-none big">Nenhum dos apps que o Modo game conhece está aberto agora. Quando você abrir o Discord, o Spotify ou um navegador, eles aparecem aqui.</div>')
        + (cl.length ? `<div class="gm-closed"><button class="gm-cbtn ${S.closed ? "on" : ""}" id="gmclosedbtn" data-a="closed" data-f="closed" aria-expanded="${S.closed}">${ICON("chev")}
            <span>Fechados agora: ${cl.map((a) => esc(a.label)).join(", ")}</span><span class="r">${S.closed ? "Esconder" : "Ver regras"}</span></button>
            ${S.closed ? `<div class="gm-cl">${cl.map((a) => `<div class="gm-app slim" data-row="${a.id}" id="gmr-${a.id}"></div>`).join("")}</div>` : ""}</div>` : "");
    }
    for (const a of run) {
      const el = document.getElementById("gmr-" + a.id);
      if (!el) continue;
      el.classList.toggle("open", S.open.has(a.id));
      el.classList.toggle("act", a.state !== "idle" || !!a.frozen_until);
      put(el, rowMain(a) + (S.open.has(a.id) ? rowDetail(a) : ""));
    }
    if (S.closed) for (const a of cl) put(document.getElementById("gmr-" + a.id), closedRow(a));
    S.fresh = null;
  }

  async function setRule(a, rule) {
    if (!a || a.rule === rule) return;
    if (rule === "freeze") {
      if (!canFreeze(a)) return;
      if (!await confirmBox({ title: `Congelar o ${a.label} inteiro durante os jogos?`, danger: true, ok: "Congelar tudo",
        body: `Com um jogo aberto e o ${a.label} fora da tela, o app inteiro fica parado: ${warnOf(a)}.\n\nEle volta quando o jogo fecha ou quando você abre o app. No Automático, a chamada e a música continuam e só o resto sai da RAM.` })) return;
    }
    const d = await act(() => api.gm_rule(a.id, rule));
    if (!d) return toast("Não consegui mudar a regra.");
    set(d);
    if (S.prev) loadPreview(false);                      // a simulação aberta ou guardada passa a usar a regra nova
  }
  async function freezeNow(a) {
    if (!a || !canFreeze(a)) return;
    const t = nowS();
    const pick = await choiceBox({ title: `Congelar o ${a.label} agora?`,
      body: `O app inteiro fica parado: ${warnOf(a)}. Ele para de usar o processador e a RAM dele é liberada.\n\nVolta sozinho no prazo, quando você clicar em Descongelar ou quando fechar o WebDark. Por quanto tempo?`,
      options: MINUTES.map((m) => ({ id: String(m), label: `${m} min`, hint: `Volta às ${hhmm(t + m * 60)}`, primary: m === 30 })) });
    if (!pick) return;
    const r = await act(() => api.mem_freeze(a.id, +pick));
    if (ok(r)) toast("" + r.msg);
    refresh();
  }
  async function unfreeze(id) {
    const r = await act(() => api.mem_unfreeze(id || null));
    if (ok(r)) toast("" + r.msg);
    refresh();
  }

  // ---- o que aconteceu
  function paintLog() {
    const box = $("#gmlog");
    if (!box || !S.st) return;
    const log = (S.st.log || []).slice(-20).reverse();
    put(box, log.length ? `<ol>${log.map((e) => `<li><time>${hhmm(e.t)}</time><span>${esc(e.msg)}</span></li>`).join("")}</ol>`
      : '<div class="gm-none">Nada ainda. Quando um jogo abrir, o que o Modo game fizer aparece aqui.</div>');
  }

  // ---- perfis (gamemode.PRESETS): o que sai do caminho enquanto o jogo roda
  const PROFILES = [
    ["leve", "Leve", "Só alivia o que está fora da tela. Nenhum app é fechado e nenhum serviço é parado."],
    ["normal", "Normal", "Também pausa o Windows Update e os atualizadores, segura apps pesados e fecha a sincronização (OneDrive e Dropbox)."],
    ["agressivo", "Agressivo", "Tudo do Normal, e ainda fecha apps de conversa, o Vincular ao Celular e os Widgets, e para a busca do Windows e a impressora."],
    ["custom", "Personalizado", "Você escolhe item por item, logo abaixo."],
  ];
  const REOPEN = [["ask", "Perguntar se reabre"], ["always", "Reabrir sozinho"], ["never", "Não reabrir"]];
  const options = (list, cur) => list.map(([k, t]) => `<option value="${k}" ${k === cur ? "selected" : ""}>${t}</option>`).join("");

  function paintProfiles() {
    const box = $("#gmprof");
    if (!box || !S.st || !S.st.profile) return;
    const st = S.st, p = st.profile, o = st.opts || {}, games = st.games || [];
    const cur = PROFILES.find((x) => x[0] === p) || PROFILES[0];
    const items = EXTRAS.filter(([k]) => o[k]).map(([, t]) => `<span>${t}</span>`).join("");
    const perGame = [["", "Usar o geral"], ...PROFILES];
    put(box, `<div class="gm-prhd"><div><b>Perfil durante o jogo</b><span>Vale para todos os jogos.</span></div>
        <div class="gm-seg" role="radiogroup" aria-label="Perfil durante o jogo">${PROFILES.map(([k, t]) =>
          `<button role="radio" aria-checked="${p === k}" class="${p === k ? "on" : ""}" data-prof="${k}" data-f="prof:${k}">${t}</button>`).join("")}</div></div>
      <p class="gm-ln">${cur[2]}</p>
      ${p === "custom" ? "" : `<div class="gm-chips">${items}</div>`}
      ${!st.admin && (o.updates || o.indexer || o.spooler) ? '<p class="gm-ln care">Sem administrador: os serviços do Windows ficam de fora.</p>' : ""}
      ${(st.closed || []).length ? `<p class="gm-ln">Fechados agora: ${st.closed.map(esc).join(", ")}.</p>` : ""}
      ${o.sync || o.chat ? `<label class="gm-sel"><span>Quando o jogo fechar</span><select data-reopen data-f="reopen">${options(REOPEN, st.reopen)}</select></label>` : ""}
      ${games.length ? `<div class="gm-games"><button class="link" data-a="games" data-f="games" aria-expanded="${S.games}">${S.games ? "Esconder os jogos" : "Escolher um perfil por jogo"}</button>
        ${S.games ? games.map((g) => `<label class="gm-sel"><span>${esc(g.name)}</span><select data-game="${esc(g.exe)}" data-f="game:${esc(g.exe)}">${options(perGame, g.profile)}</select></label>`).join("") : ""}</div>` : ""}`);
  }
  function paintAuto(st) {
    const box = $("#gmauto");
    if (!box || !st) return;
    box.innerHTML = `<div class="gm-prhd"><div><b>Ao abrir um jogo</b><span>Um aviso no canto pergunta o que fechar: janelas do Windows e apps da bandeja. Precisa do Modo game ligado.</span></div>
        <button class="ghost sm" data-ao="now">Otimizar agora</button></div>
      <label class="gm-sel"><span>Fechar o que já liberei sem perguntar</span><input type="checkbox" data-ao="auto" ${st.auto ? "checked" : ""}></label>
      ${st.allow.length ? `<p class="gm-ln">Liberados: ${st.allow.map((a) => `${esc(a.name)} <button class="link" data-ao="rm" data-exe="${esc(a.exe)}">tirar</button>`).join("  ")}</p>`
        : '<p class="gm-ln">Nada liberado ainda: você marca no primeiro aviso.</p>'}`;
    box.onclick = async (e) => {
      const a = e.target.dataset.ao;
      if (a === "now") await api.ao_now();
      else if (a === "auto") paintAuto(await api.ao_set(e.target.checked));
      else if (a === "rm") paintAuto(await api.ao_remove(e.target.dataset.exe));
    };
  }
  async function setProfile(name) {
    if (!S.st || S.st.profile === name) return;
    if (name === "agressivo" && !await confirmBox({ title: "Usar o perfil Agressivo?", ok: "Usar Agressivo", danger: true,
      body: "Com um jogo aberto, ele fecha o OneDrive, o Dropbox e os apps de conversa (Teams, WhatsApp, Telegram, Skype, Zoom) que não estejam em chamada nem na tela. O que não estiver salvo neles pode se perder.\n\nQuando o jogo fechar, o WebDark pergunta se reabre." })) return;
    const d = await act(() => api.gm_profile(name));
    if (!d) return toast("Não consegui mudar o perfil.");
    set(d);
  }
  async function change(e) {
    const el = e.target;
    if (el.dataset.reopen === undefined && el.dataset.game === undefined) return;
    const d = await act(() => el.dataset.game !== undefined ? api.gm_game_profile(el.dataset.game, el.value) : api.gm_reopen_pref(el.value));
    if (!d) return toast("Não consegui mudar essa opção.");
    set(d);
  }

  // ---- o jogo fechou: reabrir o que o perfil fechou? (vale em qualquer tela)
  let asking = false;
  async function askReopen(d) {
    const list = (d && d.apps) || [];
    if (!list.length || asking) return;
    asking = true;
    try {
      const r = await modalBox(`<div class="dialog"><h3>Reabrir o que foi fechado?</h3><div class="body html">
          <p>O Modo game fechou estes apps para o jogo:</p>
          ${list.map((a) => `<label class="gm-ck"><input type="checkbox" value="${esc(a.id)}" checked><span>${esc(a.label)}</span></label>`).join("")}
          <label class="gm-ck keep"><input type="checkbox" id="gmremember"><span>Não perguntar de novo (fazer sempre o que eu escolher agora)</span></label></div>
          <div class="btns"><button class="ghost" data-r="0">Agora não</button><button class="btn" data-r="1">Reabrir</button></div></div>`, null, (m, done) => {
        m.onclick = (e) => {
          const b = e.target.closest("[data-r]");
          if (!b) return;
          done({ ids: b.dataset.r === "1" ? [...m.querySelectorAll("input[value]:checked")].map((i) => i.value) : [],
            remember: m.querySelector("#gmremember").checked });
        };
        $(".btn", m).focus();
      });
      if (r) await act(() => api.gm_reopen(r.ids, r.remember));    // Esc: fica para a próxima
    } finally { asking = false; }
  }
  on("gm:reopen", askReopen);
  // ficou app fechado de antes (o WebDark ou o PC desligou no meio): pergunta na abertura
  setTimeout(() => api.gm_reopen_pending().then((apps) => askReopen({ apps })).catch(() => {}), 2500);

  // ---- cliques (um ouvinte só, na tela)
  async function click(e) {
    const b = e.target.closest("button");
    if (!b || b.disabled || !$("#gm").contains(b)) return;
    const row = b.closest("[data-row]"), a = row && findApp(row.dataset.row);
    if (b.id === "gmsw") return toggleAuto();
    if (b.id === "gmprev") return loadPreview(true);
    if (b.dataset.x) return toggleExtra(b.dataset.x);
    if (b.dataset.prof) return setProfile(b.dataset.prof);
    if (b.dataset.rule) return setRule(a, b.dataset.rule);
    switch (b.dataset.a) {
      case "open":
        if (S.open.has(a.id)) S.open.delete(a.id);
        else {
          S.open.add(a.id); S.fresh = a.id;
          if (!S.st.active && (!S.prev || Date.now() - S.prevAt > 10000)) loadPreview(false);
        }
        return paint();
      case "closed": S.closed = !S.closed; return paint();
      case "games": S.games = !S.games; return paint();
      case "noplan": S.plan = false; return paint();
      case "replan": return loadPreview(true);
      case "fnow": return freezeNow(a);
      case "unfreeze": return unfreeze(a && a.id);
      case "unfreezeall": return unfreeze(null);
    }
  }

  return {
    mount(el) {
      S.html = {};
      el.innerHTML = head("Modo game", "Mais RAM e processador para o jogo, sem cortar a chamada nem a música.") + `
        <div class="gm" id="gm">
          <section class="gm-hero" id="gmhero"></section>
          <section class="gm-prof" id="gmprof" aria-label="Perfil durante o jogo"></section>
          <section class="gm-ext" id="gmext" aria-label="Durante o jogo"></section>
          <section class="gm-prof" id="gmauto" aria-label="Ao abrir um jogo"></section>
          <section class="gm-plan" id="gmplan" hidden></section>
          <div class="gm-sec"><div><h2>Seus apps em segundo plano</h2>
            <div class="muted">A regra de cada app vale só com um jogo aberto e o app fora da tela.</div></div><div id="gmsectools"></div></div>
          <section class="gm-apps" id="gmapps">
            <div class="gm-lh"><span>App</span><span>RAM agora</span><span>Durante um jogo</span><span></span></div>
            <div id="gmrows"></div></section>
          <div class="gm-sec"><div><h2>O que aconteceu</h2></div></div>
          <section class="gm-log" id="gmlog"></section>
        </div>`;
      $("#gm").addEventListener("click", click);
      $("#gm").addEventListener("change", change);
      paint();
    },
    show() {
      api.ao_state().then(paintAuto);
      refresh();
      clearInterval(S.timer);
      S.timer = setInterval(() => { if (alive()) refresh(); else { clearInterval(S.timer); S.timer = null; } }, 2000);
    },
    unmount() { clearInterval(S.timer); S.timer = null; },
  };
})();
