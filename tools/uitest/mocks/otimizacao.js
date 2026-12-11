// Mocks das telas de Otimização: Início, FPS (Ajustes e Verificação), Input Lag, Sistema > Ajustes, Armazenamento,
// Privacidade, Configurações, Arquivos grandes e Recomendações. Formatos copiados de webapi.py e dos módulos Python.
// Cenários (mude antes de abrir a tela, com page.evaluate): window.SCEN = { admin, empty, nulls, fail, longText, recsOn }
//   admin: o Python responde como administrador (ponha também INFO.admin = true) ·
//   empty: listas vazias · nulls: o Python devolve null/{} · fail: aplicar dá errado · longText: nomes enormes.
(() => {
  const SC = () => window.SCEN || {};
  const GB = 1073741824;
  const L = (s) => (SC().longText ? s + " — " + "texto muito comprido que não cabe na linha ".repeat(3) : s);
  const warn = (name, what, risks, risk, reboot) => (risk ? `RISCO ${risk === "alto" ? "ALTO" : "MÉDIO"}.\n\n` : "")
    + `${name}\n\nO QUE FAZ:\n${what}\n\nO QUE PODE DAR ERRADO:\n${risks}\n\nCOMO DESFAZER: clique em Desfazer neste mesmo ajuste.`
    + (reboot ? "\n\nPrecisa reiniciar o PC para valer." : "") + "\n\nQuer mesmo continuar?";

  // ---- ajustes do usuário (tweaks_list): sem "available" (o JS põe true), sem warning
  const USER = [
    ["gamebar", "Desligar a gravação da Xbox Game Bar", "Para de gravar em segundo plano.", "fps", "Jogos", "", false],
    ["mouseacc", "Desligar a aceleração do mouse", "O ponteiro anda o mesmo tanto que a sua mão.", "input", "Mouse e teclado", "", true],
    ["keydelay", "Repetição de tecla mais rápida", "Menos espera ao segurar uma tecla.", "input", "Mouse e teclado", "", false],
    ["anim", "Menos animações do Windows", "Janelas abrem na hora.", "system", "Desempenho e interface", "", false],
    ["transp", "Desligar transparência", "Menos trabalho para a placa de vídeo.", "system", "Desempenho e interface", "medio", false],
    ["ads", "Desligar anúncios no menu Iniciar", "Sem sugestões de apps.", "privacy", "Telemetria e anúncios", "", false],
    ["adid", "Desligar o ID de anúncios", "Os apps não te rastreiam para anúncio.", "privacy", "Telemetria e anúncios", "", true],
    ["explorer_ext", "Mostrar a extensão dos arquivos", "Ajuda a ver vírus disfarçado (foto.jpg.exe).", "privacy", "Explorer e barra de tarefas", "", false],
  ];
  const SYS = [
    ["hags", "Agendamento de GPU por hardware", "A placa organiza a própria fila.", "fps", "GPU", "", true, true, true],
    ["fso", "Desligar otimizações de tela cheia", "Tela cheia de verdade.", "fps", "Jogos", "medio", false, false, true],
    ["mpo", "Desligar o MPO", "Corrige piscadas em alguns PCs.", "fps", "GPU", "", true, false, true],
    ["timer", "Timer do Windows mais preciso", "Menos atraso entre quadros.", "input", "Timer e kernel", "", true, false, true],
    ["hpet", "Desligar o HPET", "Pode reduzir o atraso; em alguns PCs piora.", "input", "Timer e kernel", "alto", true, false, true],
    ["throttle", "Desligar o power throttling", "O Windows não segura a CPU.", "system", "CPU e kernel", "", false, false, true],
    ["core_park", "Desligar o estacionamento de núcleos", "Todos os núcleos prontos.", "system", "CPU e kernel", "medio", false, false, true],
    ["ultimate", "Plano de energia Desempenho máximo", "", "system", "Energia", "", false, false, false],
    ["lastaccess", "Não gravar a data do último acesso", "Menos escrita no disco.", "storage", "Armazenamento", "", false, false, true],
    ["8dot3", "Desligar nomes curtos 8.3", "Menos trabalho do NTFS.", "storage", "Armazenamento", "medio", true, false, true],
    ["diagtrack", "Desligar a telemetria (DiagTrack)", "Para de mandar dados à Microsoft.", "privacy", "Serviços", "", false, false, true],
    ["sysmain", "Desligar o SysMain", "Menos disco em segundo plano.", "privacy", "Serviços", "medio", false, true, true],
    ["cortana", "Desligar a Cortana", "", "privacy", "Programas instalados", "", false, false, true],
  ];
  const state = (window.MOCK_TW = {});            // ajustes ligados nesta sessão (o teste pode limpar)
  const userList = () => USER.map(([key, name, desc, screen, group, risk, on]) =>
    ({ key, name: L(name), desc: L(desc), on: key in state ? state[key] : on, privacy: screen === "privacy", screen, group, risk }));
  const sysItems = () => SYS.map(([key, name, desc, screen, group, risk, reboot, on, available]) =>
    ({ key, name: L(name), desc: L(desc), on: key in state ? state[key] : on, available, group, reboot, screen, risk, auto: key !== "throttle",
      warning: warn(L(name), "Muda uma configuração do Windows ligada a isso.", "Em alguns PCs pode não ajudar.", risk, reboot) }));

  Object.assign(window.MOCK, {
    // objeto (não função): sistema.js faz { ...M.info }. Administrador: SCEN.admin (o teste também põe INFO.admin).
    info: { ...(window.MOCK.info || {}), version: "1.4.6", pc: "PC-TESTE", drives: ["C:\\", "D:\\"], history_total: 0, name: "WebDark" },

    // ---- ajustes
    tweaks_list: () => (SC().nulls ? null : SC().empty ? [] : userList()),
    tweak_set: (key, on) => { if (SC().fail) return false; state[key] = !!on; return true; },
    systweaks_scan: () => {
      if (SC().nulls) return emit("sys:state", { items: [], kind: null, trim: null }, 3000);
      emit("sys:state", { items: SC().empty ? [] : sysItems(), kind: "SSD", trim: SC().trimOff ? false : true }, 2500);
    },
    systweak_set: (key, on) => {
      if (!SC().admin) return false;
      const ok = !SC().fail;
      if (ok) state[key] = !!on;
      emit("sys:applied", { key, on: !!on, ok, msg: ok ? "" : "O Windows não deixou mudar.", note: ok && on ? "Ponto de restauração criado." : "" }, 1500);
      return true;
    },
    optimize_all: () => {
      const todo = userList().filter((t) => !t.risk && !t.on).concat(SC().admin ? sysItems().filter((t) => t.available && !t.risk && !t.on) : []);
      const n = todo.length;
      if (SC().admin) emit("opt:progress", { i: 0, n, name: "Criando um ponto de restauração" }, 100);
      todo.forEach((t, i) => emit("opt:progress", { i: i + 1, n, name: t.name }, 800 + i * 500));
      todo.forEach((t) => { if (!SC().fail) state[t.key] = true; });
      emit("opt:done", { applied: SC().fail ? [] : todo.map((t) => ({ key: t.key, name: t.name, msg: "" })),
        failed: SC().fail ? todo.map((t) => ({ key: t.key, name: t.name, msg: "Acesso negado." })) : [], reboot: true, admin: !!SC().admin, note: "" }, 1000 + n * 500);
      return true;
    },
    trim_enable: () => !!SC().admin,
    optimize_disk: () => {
      if (!SC().admin) return false;
      ["Otimizador de Unidade", "Executando ReTrim em (C:)...", "OK."].forEach((l, i) => emit("perf:log", l, 600 * (i + 1)));
      emit("perf:opt_done", null, 2500);
      return true;
    },
    drive_kinds: () => (SC().nulls ? {} : { "C:": { kind: "NVMe", model: L("Samsung SSD 980 1TB") }, "D:": { kind: "HDD", model: "ST2000DM008" } }),

    // ---- Início
    summary: () => {
      if (SC().nulls) return emit("summary", { free: 0, total: 0, done: true }, 400);
      emit("summary", { free: 120 * GB, total: 476 * GB, ram_pct: 61 }, 300);
      emit("summary", { free: 120 * GB, total: 476 * GB, startup: 9, ram_pct: 61 }, 1200);
      emit("summary", { free: 120 * GB, total: 476 * GB, startup: 9, junk: 3.4 * GB, ram_pct: 61, done: true }, 2500);
    },
    quick_clean: () => {
      const names = ["Arquivos temporários", "Cache dos navegadores", "Lixeira", "Restos do Windows Update"];
      names.forEach((name, i) => { emit("clean:step", { i, n: names.length, name }, 500 * (i + 1)); emit("clean:freed", { name, freed: 200e6 }, 500 * (i + 1) + 200); });
      emit("clean:done", { freed: 800e6, before: 120 * GB, after: 121 * GB }, 500 * names.length + 600);
    },
    live: () => (SC().nulls ? null : {
      cpu: 10 + Math.random() * 40, ram_pct: 55 + Math.random() * 10, ram_used: 9 * GB, ram_total: 16 * GB, uptime: 3600,
      drives: SC().empty ? [] : [{ root: "C:\\", total: 476 * GB, used: 356 * GB, free: 120 * GB }, { root: "D:\\", total: 1863 * GB, used: 1800 * GB, free: 63 * GB }],
      disk_io: Date.now() * 3000, t: Date.now() / 1000 }),
    ping: () => (SC().nulls ? null : Math.round(12 + Math.random() * 20)),
    specs: () => emit("specs", SC().nulls ? { cards: [] } : { cards: [
      { icon: "", k: "Computador", v: L("ASUS ROG Strix B550-F"), s: "" },
      { icon: "", k: "Processador", v: L("AMD Ryzen 7 5800X 8-Core Processor"), s: "8 núcleos • 16 threads • até 3.8 GHz" },
      { icon: "", k: "Placa de vídeo", v: "NVIDIA GeForce RTX 3070", s: "" },
      { icon: "", k: "Memória RAM", v: "16 GB DDR4 • 2133 MHz", s: "2 pente(s)" },
      { icon: "", k: "Sistema", v: "Windows 11 Pro", s: "build 22631 • 64 bits" },
      { icon: "", k: "Discos", v: "Samsung SSD 980 1TB (932 GB) • ST2000DM008 (1863 GB)", s: "HDD • SSD" }], boot: 3600 }, 2000),

    // ---- FPS > Verificação (gamecheck.scan + webapi.game_scan)
    game_scan: () => {
      emit("game:stage", "hw", 100);
      emit("game:stage", "games", 1800);
      if (SC().nulls) return emit("error", "Falhou ao ler o hardware.", 2500);
      emit("game:scan", {
        gpus: [{ name: L("NVIDIA GeForce RTX 3060 Laptop GPU"), vendor: "NVIDIA", url: "https://www.nvidia.com/drivers", version: "31.0.15.3623", date: "2023-05-01", days: 560, integrated: false },
          { name: "AMD Radeon(TM) Graphics", vendor: "AMD", url: "https://www.amd.com/support", version: "30.0.13", date: "2024-10-01", days: 70, integrated: true }],
        hybrid: true, gpu_pref: { games: 3, exes: 5, set: 2 }, game_names: ["Counter-Strike 2", "Valorant", "Fortnite", "Elden Ring"],
        displays: [{ device: "\\\\.\\DISPLAY1", name: "Monitor genérico", adapter: "NVIDIA", primary: true, width: 1920, height: 1080, hz: 60, max_hz: 144 }],
        wrong_port: [], ram: { kind: "DDR4", speed: 2133, sticks: 2, desktop: true, suspect: true }, hvci: true, hags: false, game_mode: false,
        gpu_pref_written: 0, hdd_games: { games: ["Elden Ring"], ssd: "C: (120 GB livres)" } }, 3500);
    },
    game_gpu_apply: () => ({ ok: true, msg: "3 executáveis de jogos marcados para a placa dedicada." }),
    game_gpu_add: () => ({ ok: false, msg: "Nenhum arquivo escolhido." }),
    game_gpu_undo: () => ({ ok: true, msg: "0 jogos voltaram à escolha automática do Windows." }),
    game_refresh_set: (dev, hz) => ({ ok: true, msg: `Monitor em ${hz} Hz.` }),
    game_hags_set: () => (SC().admin ? { ok: true, msg: "Agendamento de GPU ligado. Reinicie o PC para valer." } : { ok: false, msg: "Precisa de administrador." }),
    game_mode_enable: () => { if (SC().fail) throw new Error("PermissionError"); return { ok: true, msg: "Modo de Jogo ligado." }; },
    game_open: () => true,

    // ---- Arquivos grandes
    scan_files: () => {
      for (let i = 1; i <= 6; i++) emit("scan:progress", { n: i * 4000, dir: "C:\\Users\\Ana\\AppData\\Local\\Pasta" + i }, 400 * i);
      emit("scan:progress", { n: -1 }, 2800);
      const rows = SC().empty ? [] : Array.from({ length: 14 }, (_, i) => {
        const level = ["ok", "care", "danger"][i % 3];
        return { id: i, path: `C:\\Users\\Ana\\${L("Downloads")}\\arquivo_grande_${i}.${["iso", "mp4", "sys"][i % 3]}`, size: (14 - i) * 700e6,
          level, label: { ok: "SEGURO", care: "CUIDADO", danger: "NÃO APAGUE" }[level], reason: L("Imagem de disco baixada"), in_use: false };
      });
      emit("scan:done", rows, 3400);
    },
    trash: (paths) => (SC().nulls ? null : { done: SC().fail ? [] : paths, failed: SC().fail ? paths.map((p) => ({ path: p, err: "Em uso" })) : [], freed: paths.length * 700e6 }),
    reveal: () => null,

    // ---- Configurações
    restore_point: () => (SC().admin ? { ok: true, msg: "Ponto de restauração criado." } : { ok: false, msg: "Precisa de administrador." }),
    update_check_now: () => { if (SC().fail) throw new Error("rede"); return { found: false, version: "1.4.6" }; },
    set_theme: () => true,

    // ---- Recomendações (usage_state, rec_state)
    usage_state: () => (SC().nulls ? null : {
      on: !!SC().recsOn, running: !!SC().recsOn, background: false, observed_days: 3.4, active_days: 3, size_kb: 41,
      cfg: { min_days: 7, low_min_week: 10 }, never: SC().recsOn ? [L("spotify.exe")] : [],
      top: [{ exe: "chrome.exe", name: "Chrome", fg_min: 600, ram_mb: 1800 }, { exe: "discord.exe", name: "Discord", fg_min: 90, ram_mb: 450 }] }),
    usage_set: (on) => { window.SCEN = { ...SC(), recsOn: !!on }; return window.MOCK.usage_state(); },
    usage_clear: () => window.MOCK.usage_state(),
    usage_cfg_set: () => window.MOCK.usage_state(),
    rec_state: () => (SC().nulls ? null : !SC().recsOn ? { on: false, ready: false, observed_days: 0, days_left: 7, need_days: 7, recs: [], notify: null } : {
      on: true, ready: true, observed_days: 9, days_left: 0, need_days: 7, notify: null,
      recs: [
        { id: "heavy:discord.exe", kind: "heavy", exe: "discord.exe", name: "Discord", title: L("Discord pesa enquanto você joga"), text: "Gasta cerca de 450 MB quando você joga.",
          ram_mb: 450, running: true, actions: ["close"], tip: "",
          alts: [{ name: "Discord no navegador", badge: "oficial", why: "Gasta menos memória.", how: "Abra discord.com/app.", evidence: "Medido aqui." },
            { name: "Vesktop", badge: "aberto", why: "Mais leve.", how: "Instale do site.", evidence: "Comunidade." }] },
        { id: "startup:onedrive.exe", kind: "startup", exe: "onedrive.exe", name: "OneDrive", title: "OneDrive abre com o Windows e você quase não usa", text: "3 min por semana.",
          ram_mb: 120, running: false, actions: ["startup_off"], tip: "", alts: [] },
        { id: "hot:cpu", kind: "hot", exe: "cpu", name: "Processador", title: "O processador esquentou durante o jogo", text: "Chegou a 92 °C.", ram_mb: 0, running: false, actions: ["thermal"], tip: "", alts: [] },
      ] }),
    rec_act: (id, a) => (a === "close" ? { ok: true, msg: "Discord fechado. Liberou cerca de 450 MB.", freed_mb: 450 }
      : a === "startup_off" ? { ok: true, msg: "OneDrive: não liga mais com o Windows. Dá pra desfazer em Apps → Inicialização." } : { ok: true, msg: "" }),
    rec_open_alt: () => true,
  });
})();
