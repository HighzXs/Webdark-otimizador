// Saúde > Travadas: o que o PC fazia quando engasgou, congelou ou desligou, no jogo e fora dele (travadas.py).
// Ordem da tela: o que mais trava (e o que fazer), quantas vezes, quando, por quê e só então cada momento.
Pages.travadas = (() => {
  let timer = null, seen = "";
  const KINDS = [["engasgo", "Engasgos", "Engasgou"], ["congelou", "Congelamentos", "Congelou"], ["desligou", "Desligamentos", "Desligou sozinho"]];
  // categoria pela frase da causa (travadas.verdict): [teste, ícone, nome curto, o que fazer]
  const CATS = [
    [/trazendo a mem[óo]ria/i, "mem", "Memória esvaziada", "Evite esvaziar a memória (RAMMap, limpadores) com o PC em uso: ele engasga trazendo tudo de volta."],
    [/trazendo dados/i, "storage", "Leitura do disco", "Espere terminar de carregar. Se for sempre, veja qual programa está aberto."],
    [/mem[óo]ria/i, "mem", "Memória RAM", "Feche os programas pesados (no Início, passo Fechar programas)."],
    [/v[íi]deo/i, "game", "Placa de vídeo", "Baixe a qualidade gráfica ou atualize o driver de vídeo."],
    [/disco/i, "storage", "Disco", "Pause sincronização e downloads."],
    [/esquentou|clock/i, "bolt", "Temperatura", "Limpe a ventoinha e ligue o vigia na aba Temperatura."],
    [/driver segurou/i, "settings", "Driver", "Atualize os drivers de rede, áudio e vídeo."],
    [/hardware/i, "shield", "Hardware", "Tire o overclock. Se continuar, teste memória e fonte."],
    [/disputou|muito o disco/i, "apps", "Outro programa", "Feche o programa indicado."],
    [/parou de responder/i, "apps", "Programa travado", "Se for sempre o mesmo programa, atualize ou reinstale."],
    [/processador/i, "system", "Processador", "Feche o que roda junto e baixe a opção de física ou distância."],
    [/./, "help", "Sem causa clara", "Nada saiu do normal nas medições."],
  ];
  const cat = (e) => CATS.find((c) => c[0].test(e.cause));
  const kind = (k) => KINDS.find((x) => x[0] === k) || [k, k, k];
  const hour = (t) => new Date(t * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  const dayKey = (d) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
  const took = (e) => e.kind === "desligou" ? "" : e.ms >= 1000 ? `${(e.ms / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} s` : `${e.ms} ms`;
  const times = (n) => `${n} ${n === 1 ? "vez" : "vezes"}`;

  function hero(events, groups) {
    const g = groups.find((x) => x.name !== "Sem causa clara") || groups[0];
    return `<div class="card tv-hero"><div class="tv-badge">${ICON(g.icon)}</div><div>
      <div class="muted">O que mais te trava</div><div class="tv-big">${esc(g.name)}</div>
      <div class="muted">${times(g.n)} em ${events.length} nos últimos 14 dias</div>
      <div class="tv-fix"><b>O que fazer:</b> ${esc(g.tip)}</div></div></div>`;
  }

  function chart(events) {
    const days = [...Array(14)].map((_, i) => { const d = new Date(); d.setDate(d.getDate() - 13 + i); return d; });
    const by = days.map((d) => events.filter((e) => dayKey(new Date(e.t * 1000)) === dayKey(d)));
    const max = Math.max(4, ...by.map((l) => l.length));
    return `<div class="card tv-box"><b>Quando aconteceu</b><div class="tv-chart">${days.map((d, i) => {
      const parts = KINDS.map(([k, many]) => ({ k, many, n: by[i].filter((e) => e.kind === k).length })).filter((p) => p.n);
      const label = d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" });
      const tip = `${label}: ${parts.length ? parts.map((p) => `${p.n} ${p.many.toLowerCase()}`).join(", ") : "nada"}`;
      return `<div class="tv-day" title="${esc(tip)}"><span class="tv-n">${by[i].length || ""}</span>
        <div class="tv-col">${parts.map((p) => `<i class="tv-${p.k}" style="height:${(p.n / max) * 100}%"></i>`).join("")}</div>
        <span class="tv-d">${i === 13 ? "hoje" : d.getDate()}</span></div>`;
    }).join("")}</div></div>`;
  }

  const causes = (groups) => `<div class="card tv-box"><b>Por quê</b>${groups.map((g) => `<div class="tv-cause">
      ${ICON(g.icon)}<span>${esc(g.name)}</span><div class="tv-track"><i style="width:${(g.n / groups[0].n) * 100}%"></i></div><b>${g.n}</b></div>`).join("")}</div>`;

  const moment = (e) => `<details class="card tv-ev" data-t="${e.t}">
      <summary><span class="tv-hour">${hour(e.t)}</span><span class="tv-tag"><i class="tv-${esc(e.kind)}"></i>${kind(e.kind)[2]} ${took(e)}</span>
        <span class="tv-what">${ICON(cat(e)[1])}${esc(e.cause)}</span><span class="tv-more">${ICON("chev")}</span></summary>
      <div class="tv-detail"><div>${esc(e.detail)}</div><div><b>O que fazer:</b> ${esc(cat(e)[3])}</div>
        <div><button class="${e.cause === "Não deu para saber" ? "btn sm" : "ghost sm"}" data-ai="${e.t}">Copiar para perguntar a uma IA</button></div>
        <div class="muted">${esc(e.game || "")}${e.count > 1 ? ` · ${e.count} ${(e.game || "").startsWith("Fora do jogo") ? "vezes seguidas" : "quadros travados"}` : ""}</div></div></details>`;

  function report(events) {
    if (!events.length) return `<div class="card tv-hero"><div class="tv-badge">${ICON("shield")}</div><div>
      <div class="tv-big">Nenhuma travada registrada</div><div class="muted">Deixe o WebDark aberto. O que acontecer aparece aqui.</div></div></div>`;
    const groups = CATS.map((c) => ({ icon: c[1], name: c[2], tip: c[3], n: events.filter((e) => cat(e) === c).length }))
      .filter((g) => g.n).sort((a, b) => b.n - a.n);
    let last = "";
    const list = events.slice(0, 40).map((e) => {
      const d = new Date(e.t * 1000), k = dayKey(d);
      const title = k === last ? "" : `<div class="tv-date">${k === dayKey(new Date()) ? "Hoje" : d.toLocaleDateString("pt-BR", { weekday: "long", day: "2-digit", month: "2-digit" })}</div>`;
      last = k;
      return title + moment(e);
    }).join("");
    return `${hero(events, groups)}
      <div class="tv-tiles">${KINDS.map(([k, many]) => `<div class="card tv-tile"><span><i class="tv-${k}"></i>${many}</span><b>${events.filter((e) => e.kind === k).length}</b></div>`).join("")}</div>
      <div class="tv-two">${chart(events)}${causes(groups)}</div>
      <div class="tv-list">${list}</div>`;
  }

  function paint(d) {
    if (!d || current !== "travadas") return;
    $("#tv-on").classList.toggle("on", d.on);
    $("#tv-clear").hidden = !d.events.length;
    $("#tv-now").textContent = !d.on ? "Desligado"
      : d.running ? `Vigiando ${d.running}${d.frames ? "" : " (sem ler os quadros)"}`
        : d.desktop ? "Vigiando o PC" : "Começando…";
    $("#tv-now").classList.toggle("live", !!(d.running || d.desktop));
    const sig = JSON.stringify(d.events);
    if (sig === seen) return;                       // redesenhar à toa fecharia o que você abriu
    seen = sig;
    const open = new Set($$(".tv-ev[open]").map((x) => x.dataset.t));
    $("#tv-body").innerHTML = report(d.events);
    $$(".tv-ev").forEach((x) => (x.open = open.has(x.dataset.t)));
  }

  // o texto aparece antes de copiar: a pessoa vê o que vai colar
  async function askAi(t) {
    const text = await api.travadas_report(t);
    if (!text) return toast("Esse momento não está mais guardado.");
    const yes = await confirmBox({ title: "Perguntar a uma IA", ok: "Copiar",
      bodyHtml: `<p>Copie e cole numa IA que você usa. O WebDark não envia nada. Nome do PC e da sua pasta saem do texto; nomes de programas ficam.</p>
        <textarea class="tv-ai" readonly rows="10">${esc(text)}</textarea>` });
    if (!yes) return;
    const box = document.createElement("textarea");
    box.value = text;
    document.body.appendChild(box);
    box.select();
    const ok = document.execCommand("copy");
    box.remove();
    toast(ok ? "Copiado. Agora cole na IA." : "Não consegui copiar. Selecione o texto e use Ctrl+C.");
  }

  const load = async () => paint(await api.travadas_state());

  return {
    mount(el) {
      seen = "";
      el.innerHTML = head("Travadas", "O que o PC fazia quando engasgou, congelou ou desligou, no jogo e fora dele. A causa é a mais provável, não uma certeza.") + `
        <div class="tools"><span class="muted">Vigiar o PC</span><div class="sw" id="tv-on"></div><span class="tv-now muted" id="tv-now"></span><button class="ghost" id="tv-clear" hidden>Limpar</button></div>
        <div id="tv-body" class="tv-body"></div>`;
      $("#tv-on").onclick = async (e) => paint(await api.travadas_set(!e.target.classList.contains("on")));
      $("#tv-body").onclick = (e) => { const b = e.target.closest("[data-ai]"); if (b) askAi(+b.dataset.ai); };
      $("#tv-clear").onclick = async () => {
        if (await confirmBox({ title: "Apagar o histórico de travadas?", body: "Os registros não voltam.", ok: "Apagar", danger: true })) paint(await api.travadas_clear());
      };
    },
    show() { load(); timer = setInterval(() => !document.hidden && load(), 5000); },
    unmount() { clearInterval(timer); },
  };
})();
