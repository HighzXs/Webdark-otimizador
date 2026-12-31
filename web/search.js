// Pesquisa (botão "Pesquisar" no topo ou Ctrl+K): digite o que quer fazer e vá direto para a tela, a parte da tela ou o ajuste.
// Telas e partes: a lista LUGARES abaixo. Ajustes: Api.search_index() (nome, texto e tela, sem ler o estado do PC).
// Estilo em web/search.css (classes sb-*).
(() => {
  // [título, tela, aba, onde rolar ("#id" ou começo do texto de um título), outras palavras]
  const LUGARES = [
    ["Início: o que fazer agora", "home", "", "", "resumo otimizar tudo painel melhorar recomendacoes"],
    ["Ao vivo e ficha técnica", "protect", "live", "", "processador memoria disco ping agora especificacoes grafico"],
    ["Ajustes de FPS", "fps", "fpsadj", "", "jogo travando engasgo desempenho placa de video"],
    ["Verificar os jogos instalados", "fps", "game", "", "compatibilidade requisitos roda"],
    ["Input Lag: mouse e teclado", "input", "", "", "atraso mira clique"],
    ["Modo game", "gamemode", "", "", "perfil jogo liberar ram fechar apps segundo plano discord spotify navegador"],
    ["Ajustes de sistema", "system", "sysadj", "", "cpu processador interface energia"],
    ["Plano de energia", "system", "power", "Plano de energia", "alto desempenho maximo suspender tela bateria"],
    ["Clock da CPU", "system", "power", "Controle de clock", "processador frequencia overclock temperatura"],
    ["Liberar memória RAM", "mem", "mem", "#m-free", "limpar ram cache esvaziar"],
    ["Uso da memória agora", "mem", "mem", "#m-ram", "ram quanto esta usando"],
    ["Programas que mais usam memória", "mem", "mem", "#m-top", "ram pesado consumindo"],
    ["Trocar apps por versões mais leves", "mem", "mem", "#m-alt", "alternativa substituir discord spotify leve"],
    ["Arquivo de paginação", "mem", "mem", "#m-pf", "pagefile memoria virtual"],
    ["Ajustes de memória", "mem", "memadj", "", "compressao paginacao"],
    ["Uso da rede agora", "net", "net", "#n-live", "internet consumo grafico download upload quem esta usando"],
    ["Limitar a internet de um programa", "net", "net", "#n-lim", "limitar rede banda velocidade upload programas segundo plano qos"],
    ["Wi-Fi e adaptadores", "net", "net", "#n-wifi", "sinal placa de rede ping cabo"],
    ["Melhor DNS", "net", "net", "#n-dns", "internet lenta site nao abre cloudflare google ping"],
    ["Limitar atualizações do Windows na internet", "net", "net", "#n-do", "otimizacao de entrega p2p banda download limitar rede"],
    ["Drivers de rede", "net", "net", "#n-drv", "atualizar driver placa"],
    ["Reparar a rede", "net", "net", "#n-fix", "internet caiu sem conexao resetar winsock renovar ip"],
    ["Ajustes de rede", "net", "netadj", "", "ping latencia placa"],
    ["Armazenamento: SSD e HD", "storage", "", "", "trim desfragmentar disco"],
    ["BIOS e hardware", "bios", "", "", "xmp placa mae pecas especificacoes memoria frequencia"],
    ["Limpar arquivos inúteis", "space", "clean", "", "limpeza lixo temporarios lixeira cache espaco"],
    ["Liberar muito espaço", "space", "clean", "Extras para liberar", "hibernacao windows.old disco cheio"],
    ["Pastas que ocupam espaço", "space", "dirs", "", "disco cheio tamanho"],
    ["Arquivos grandes", "space", "files", "", "disco cheio pesado"],
    ["Arquivos duplicados", "space", "dups", "", "repetidos copias"],
    ["Downloads antigos", "space", "dl", "", "apagar baixados"],
    ["Desinstalar programas", "apps", "progs", "", "remover apps instalados"],
    ["Programas que você não usa", "space", "idleapps", "", "sem uso desinstalar parado"],
    ["Remover apps de fábrica", "apps", "bloat", "", "bloatware cortana xbox windows desinstalar"],
    ["Inicialização: o que abre com o Windows", "apps", "start", "", "ligar boot demora iniciar programas"],
    ["Privacidade e Explorador de Arquivos", "privacy", "", "", "telemetria anuncios propaganda servicos"],
    ["Saúde do PC e diagnóstico", "protect", "health", "", "disco problema atualizacoes drivers"],
    ["Consertar o Windows", "protect", "health", "Consertar o Windows", "sfc dism chkdsk reparar erro corrompido"],
    ["Temperatura", "protect", "security", "", "esquentando superaquecendo calor cpu gpu"],
    ["Benchmark", "protect", "bench", "", "testar melhores ajustes desempenho temperatura velocidade"],
    ["Travadas", "protect", "travadas", "", "travando travou engasgo lag stutter congelou desligou sozinho jogo"],
    ["Processos", "protect", "proc", "", "gerenciador de tarefas travado fechar programa pesado"],
    ["Ajuda", "help", "", "", "duvidas como funciona"],
    ["Aparência do WebDark", "settings", "", "Aparência", "cor destaque fonte tema"],
    ["Atualizações do WebDark", "settings", "", "Atualizações", "versao nova atualizar"],
    ["Ponto de restauração", "settings", "", "Proteção", "backup voltar restaurar sistema"],
  ];
  const VAZIAS = new Set("a o as os um uma de do da dos das no na nos nas em e ou para pra por com que eu meu minha quero queria como".split(" "));
  const plain = (s) => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

  let tweaks = null;                                   // lista do Python (uma vez por abertura do app)

  // nome da tela e da aba, para mostrar e para a busca achar "rede" em tudo que é da tela Rede
  function where(page, tab) {
    const item = NAV_ITEMS.find((n) => n[0] === page);
    const t = tab && Pages[page] && Pages[page].tabs && Pages[page].tabs.find((x) => x[0] === tab);
    return [item && item[1], t && t[1]].filter(Boolean).join(" › ");
  }
  const TW_PAGE = { fps: ["fps", "fpsadj"], input: ["input", ""], system: ["system", "sysadj"], mem: ["mem", "memadj"],
    net: ["net", "netadj"], storage: ["storage", ""], privacy: ["privacy", ""] };

  function entries() {
    const out = LUGARES.filter(([, page, tab]) => tab !== "game" || Pages.game)
      .map(([title, page, tab, at, words]) => ({ title, page, tab, at, words }));
    for (const t of tweaks || []) {
      const to = TW_PAGE[t.screen];
      if (to) out.push({ title: t.name, page: to[0], tab: to[1], key: t.key, words: `${t.desc} ${t.key}` });
    }
    return out;
  }

  function find(q) {
    const words = plain(q).split(/\s+/).filter((w) => w && !VAZIAS.has(w));
    if (!words.length) return entries().filter((e) => !e.key).slice(0, 8);
    const hits = [];
    for (const e of entries()) {
      const title = plain(e.title), extra = plain(e.words), path = plain(where(e.page, e.tab));
      let score = 0;
      const all = words.every((w) => {
        const s = title.includes(w) ? 5 : path.includes(w) ? 2 : extra.includes(w) ? (e.key ? 1 : 3) : 0;
        score += s;
        return s > 0;
      });
      if (all) hits.push([score + (e.key ? 0 : 1), e]);
    }
    return hits.sort((a, b) => b[0] - a[0]).slice(0, 8).map((h) => h[1]);
  }

  // ---- ir até o lugar: a tela pode demorar a desenhar, então espera o alvo aparecer
  function scrollerOf(el) {
    for (let p = el.parentElement; p; p = p.parentElement) {
      if (/(auto|scroll)/.test(getComputedStyle(p).overflowY) && p.scrollHeight > p.clientHeight) return p;
    }
    return null;
  }
  function flash(el) {
    const box = scrollerOf(el);
    if (box) box.scrollTop += el.getBoundingClientRect().top - box.getBoundingClientRect().top - 12;
    el.classList.remove("sb-hit");
    void el.offsetWidth;
    el.classList.add("sb-hit");
  }
  function target(at) {
    if (at[0] !== "#") return $$("#main h2, #main b").find((h) => h.textContent.trim().startsWith(at));
    const el = $("#main " + at);
    const head = el && el.previousElementSibling;
    return head && head.tagName === "H2" ? head : el;
  }
  let seek = 0;
  function reveal(at) {
    const id = ++seek, until = Date.now() + 8000;
    const look = () => {
      if (id !== seek) return;
      const el = target(at);
      if (el && el.offsetParent) return setTimeout(() => id === seek && flash(target(at) || el), 450);   // depois da entrada da tela
      if (Date.now() < until) setTimeout(look, 150);
    };
    look();
  }
  function open(e) {
    go(e.page, e.tab || undefined);
    if (e.key) TW.want(e.key);
    else if (e.at) reveal(e.at);
  }

  // ---- a caixa
  function search() {
    if ($(".sb") && !$("#modal").hidden) return;
    let list = [], sel = 0;
    const done = (picked) => {
      document.removeEventListener("keydown", esc_);
      closeModal(m);
      if (picked) open(picked);
    };
    const m = openModal(`<div class="dialog sb"><input class="search" id="sbq" type="text" autocomplete="off" spellcheck="false"
        placeholder="O que você quer fazer? Ex.: limitar rede" role="combobox" aria-expanded="true" aria-controls="sbl" aria-label="Pesquisar">
        <div class="sb-list" id="sbl" role="listbox"></div></div>`, () => document.removeEventListener("keydown", esc_));
    const q = $("#sbq", m), box = $("#sbl", m);
    // Esc fecha; se outra pergunta tomou o lugar da caixa, só larga o ouvinte
    function esc_(ev) {
      if (!q.isConnected) document.removeEventListener("keydown", esc_);
      else if (ev.key === "Escape") done(null);
    }
    const paint = () => {
      box.innerHTML = list.length ? list.map((e, i) => `<button class="sb-row ${i === sel ? "on" : ""}" role="option" aria-selected="${i === sel}" data-i="${i}">
          <b>${esc(e.title)}</b><span>${esc(where(e.page, e.tab))}</span></button>`).join("")
        : '<div class="sb-none">Nada encontrado. Tente outra palavra.</div>';
      const on = $(".sb-row.on", box);
      if (on) on.scrollIntoView({ block: "nearest" });
    };
    const run = () => { list = find(q.value); sel = 0; paint(); };
    q.oninput = run;
    q.onkeydown = (ev) => {
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
        ev.preventDefault();
        if (list.length) { sel = (sel + (ev.key === "ArrowDown" ? 1 : -1) + list.length) % list.length; paint(); }
      } else if (ev.key === "Enter" && list[sel]) done(list[sel]);
    };
    m.onclick = (ev) => {
      const b = ev.target.closest("[data-i]");
      if (b) done(list[+b.dataset.i]); else if (ev.target === m) done(null);
    };
    document.addEventListener("keydown", esc_);
    run();
    q.focus();
    if (!tweaks) api.search_index().then((t) => { tweaks = t || []; if (q.isConnected) run(); }).catch((e) => console.error("search_index", e));
  }

  $("#searchbtn").onclick = search;
  document.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if ($("#modal").hidden) search();                 // não passa por cima de uma pergunta aberta
    }
  });
})();
