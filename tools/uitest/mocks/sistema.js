// Mocks das telas Limpeza (Limpeza, Pastas, Duplicados, Downloads antigos), Apps, Saúde (Saúde, Temperatura, Processos)
// e Sistema > Energia e clock. Formato copiado de webapi.py (eventos e respostas reais).
// Cenários (mudar antes de abrir a tela): window.SIS = { n: 1000 (itens nas listas), empty: true (listas vazias),
//   fail: true (o Python levanta erro: só o evento "error"), long: true (nomes enormes), t: 1 (multiplica a demora) }
(() => {
  window.SIS = window.SIS || {};
  const C = () => window.SIS;
  const N = (d) => (C().empty ? 0 : C().n || d);
  const T = (ms) => ms * (C().t || 1);
  const LONG = "Nome muito comprido de verdade que não cabe na linha de jeito nenhum mesmo com a janela grande ";
  const nm = (s, i) => (C().long && i % 3 === 0 ? LONG + s : s);
  const fail = (ms) => { if (C().fail) { emit("error", "Falha simulada do PowerShell (teste)", ms); return true; } return false; };
  const M = window.MOCK;
  const prevInfo = M.info;                // não apaga o info de outro mock (objeto ou função)
  M.info = async (...a) => ({ ...(typeof prevInfo === "function" ? await prevInfo(...a) : prevInfo), drives: ["C:\\", "D:\\"] });

  // ---------------------------------------------------------- Limpeza
  const CLEAN = [["temp_user", "Arquivos temporários do usuário", 0, 1], ["temp_win", "Arquivos temporários do Windows", 1, 1],
    ["recycle", "Lixeira", 0, 1], ["browsers", "Cache dos navegadores", 0, 1], ["appcache", "Cache de apps (Discord, Spotify, Steam, Teams, VS Code, Adobe)", 0, 1],
    ["shaders", "Cache de shaders dos jogos (Steam)", 0, 0], ["thumbs", "Miniaturas e ícones em cache", 0, 1], ["wu", "Downloads do Windows Update", 1, 1],
    ["do", "Cache de entrega do Windows (Delivery Optimization)", 1, 1], ["wer", "Relatórios de erro dos programas", 0, 1], ["bsod", "Dumps de tela azul", 1, 0], ["logs", "Logs antigos do Windows", 1, 1]];
  M.clean_list = () => {
    if (fail(200)) { emit("cl:sized", true, 260); return; }
    const items = CLEAN.map(([key, name, admin, def]) => ({ key, name, desc: "Descrição curta do item " + name + ". Seguro.", admin: !!admin, default: !!def,
      warn: key === "browsers" ? "Feche os navegadores. Você pode sair de alguns sites." : "" }));
    emit("cl:list", items, T(150));
    let t = 200, dirs = 0, files = 0, bytes = 0;
    items.forEach((c, i) => {
      for (let k = 0; k < 4; k++) {
        dirs += 7; files += 120; bytes += 4e7;
        emit("cl:progress", { done: i, total: items.length, pct: Math.floor(((i + k / 4) * 100) / items.length), key: c.key, name: c.name,
          path: `C:\\Users\\Teste\\AppData\\Local\\${c.key}\\pasta ${k}\\sub`, dirs, files, bytes }, T(t)); t += 70;
      }
      emit("cl:size", { key: c.key, size: Math.round(3e6 + i * 9.7e7) }, T(t));
    });
    emit("cl:progress", { done: items.length, total: items.length, pct: 100, key: "", name: "", path: "", dirs, files, bytes }, T(t + 10));
    emit("cl:sized", true, T(t + 20));
  };
  M.clean_run = (keys) => {
    keys.forEach((k, i) => { emit("cl:step", { i, n: keys.length, name: k }, T(300 * (i + 1))); emit("cl:log", `${k}: 12.0 MB`, T(300 * (i + 1) + 50)); });
    emit("cl:done", { freed: 12e6 * keys.length }, T(300 * keys.length + 400));
  };
  M.extras_info = { hiber: 6.4e9, admin: false };
  M.hibernate_off = false;
  M.dism_cleanup = false;
  M.open_cleanmgr = null;

  // ---------------------------------------------------------- Pastas
  M.dirs_scan = (path) => {
    if (fail(300)) { emit("dirs:list", { path, items: [] }, 320); return; }   // dirs:list sai no finally, mesmo com erro
    const n = Math.min(300, N(40));
    for (let k = 1; k <= 6; k++) emit("dirs:progress", { root: path, path: path + "Pasta " + k, done: k, total: 6, pct: Math.floor((k * 100) / 6), dirs: k * 900, files: k * 9000, bytes: k * 3e9 }, T(150 * k));
    emit("dirs:list", { path, items: Array.from({ length: n }, (_, i) => ({ name: nm("Pasta " + i, i), path: path + "Pasta " + i, size: Math.round(5e10 / (i + 1)), dir: i % 4 !== 3 })) }, T(1100));
  };

  // ---------------------------------------------------------- Duplicados
  M.dups_scan = () => {
    if (fail(300)) return;
    for (let k = 1; k <= 4; k++) emit("dups:progress", `Listando arquivos… ${k * 250} candidatos`, T(200 * k));
    for (let k = 0; k < 8; k++) emit("dups:progress", `Comparando ${k * 25 + 1}/200…`, T(1000 + 200 * k));
    const n = Math.min(200, N(30));
    emit("dups:done", { total: n > 150 ? 900 : n, groups: Array.from({ length: n }, (_, i) => ({ id: i, size: 1e7 + i * 1e6,
      files: [0, 1, 2].slice(0, 2 + (i % 2)).map((j) => ({ path: `C:\\Users\\Teste\\${j ? "Downloads" : "Documentos"}\\${nm("arquivo " + i, i)}${j}.zip`, date: "03/02/2024" })) })) }, T(2800));
  };
  M.dups_trash = (paths) => ({ done: paths, failed: [], freed: paths.length * 1e7 });

  // ---------------------------------------------------------- Downloads antigos
  const LV = ["ok", "care", "danger"], LB = { ok: "PODE APAGAR", care: "CUIDADO", danger: "NÃO APAGUE" };
  M.dl_scan = () => {
    if (fail(300)) return;
    for (let k = 1; k <= 5; k++) emit("dl:progress", { dirs: k * 12, found: k * 7, dir: `C:\\Users\\Teste\\Downloads\\pasta ${k}\\interna` }, T(200 * k));
    const n = Math.min(200, N(40));
    emit("dl:progress", { risk: n }, T(1300));
    emit("dl:done", Array.from({ length: n }, (_, i) => { const level = LV[i % 3]; return { id: i, path: `C:\\Users\\Teste\\Downloads\\${nm("setup" + i, i)}.exe`,
      rel: `${nm("setup" + i, i)}.exe`, size: 1e8 - i * 1e5, level, label: LB[level], reason: "Instalador velho: dá para baixar de novo." }; }), T(1800));
  };
  M.trash = (paths) => ({ done: paths, failed: [], freed: paths.length * 5e7 });
  M.reveal = null;

  // ---------------------------------------------------------- Apps
  const BL = ["lixo", "opcional", "outro"];
  M.bloat_scan = () => {
    if (fail(400)) return;
    const n = N(30);
    emit("bloat:list", Array.from({ length: n }, (_, i) => ({ id: String(i), name: "Microsoft.App" + i, friendly: nm("App " + i, i), desc: "Desc do app " + i, level: BL[Math.min(2, Math.floor((i * 3) / Math.max(1, n)))] })), T(1500));
  };
  M.bloat_remove = (ids) => {
    emit("bloat:log", "Sem admin: sem ponto de restauração (os apps voltam pela Store).", T(100));
    ids.forEach((id, i) => emit("bloat:log", "removido: App " + id, T(200 + i * 100)));
    emit("bloat:done", ids.length, T(300 + ids.length * 100));
  };
  const progs = (pre) => Array.from({ length: N(80) }, (_, i) => ({ id: pre + i, name: nm("Programa " + i, i), publisher: i % 5 ? "Editora " + (i % 7) : "", size: i % 6 ? 1e6 * (i + 1) : 0, suspect: i < 3 }));
  M.progs_scan = () => { if (fail(400)) return; emit("progs:list", progs(""), T(1200)); };
  M.progs_idle_scan = () => {
    if (fail(400)) return;
    emit("idle:stage", "list", T(100)); emit("idle:stage", "usage", T(900));
    emit("idle:list", { items: progs("u").map((p, i) => ({ ...p, days: i % 4 ? 60 + i * 9 : null, installed_days: 300 })), prefetch: false, limit: 60, observing: false }, T(1600));
  };
  M.prog_uninstall = true;
  M.progs_uninstall_many = (ids) => {
    ids.forEach((id, i) => emit("progs:q", { i, n: ids.length, name: "Programa " + id, wait: i > 0 }, T(200 + i * 800)));
    emit("progs:qdone", { removed: ids.length - 1, kept: 1, skipped: 0, failed: 0, opened: 0, cancelled: 0 }, T(400 + ids.length * 800));
    return true;
  };
  M.progs_queue_skip = null; M.progs_queue_stop = null;
  const KINDS = ["run", "folder", "task", "service"], ADV = ["off", "keep", "?"];
  M.start_scan = () => {
    if (fail(400)) return;
    emit("start:stage", "run", T(100)); emit("start:stage", "task", T(600)); emit("start:stage", "service", T(1100));
    const n = N(25);
    emit("start:list", Array.from({ length: n }, (_, i) => ({ id: String(i), kind: KINDS[Math.floor((i * 4) / Math.max(1, n))], name: nm("Item de inicialização " + i, i),
      command: "\"C:\\Program Files\\App\\app.exe\" --background --muito-comprido " + "x".repeat(i % 3 ? 10 : 200), where: "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run",
      enabled: i % 3 !== 0, advice: ADV[i % 3], note: "Explicação do que esse item faz.", admin: KINDS[Math.floor((i * 4) / Math.max(1, n))] !== "run" })), T(1600));
  };
  M.start_set = () => ({ ok: true, msg: "" });
  M.start_disable_recommended = () => emit("start:bulk", { done: 3, failed: [] }, T(700));

  // ---------------------------------------------------------- Saúde
  M.health_scan = () => {
    emit("health:stage", "disks", T(100));
    emit("health:disks", C().empty ? [] : [{ name: "Samsung SSD 970 EVO Plus 1TB", kind: "SSD", size: 1e12, level: "ok", headline: "Disco saudável.", details: ["Desgaste 3%", "41 °C", "8.211 horas ligado"] },
      { name: nm("HD Seagate 2TB", 0), kind: "HDD", size: 2e12, level: "care", headline: "Alguns erros de leitura.", details: ["12 erros de leitura"] }], T(1500));
    emit("health:stage", "diag", T(1550));
    if (fail(T(2500))) return;
    emit("health:diag", [["ok", "C:\\ tem 120 GB livres."], ["care", "Reinício pendente do Windows Update."], ["bad", "Antivírus desligado."]], T(2800));
  };
  M.updates_check = () => {
    emit("health:ustage", "updates", T(100)); emit("health:ustage", "drivers", T(1500));
    emit("health:upd", { updates: [{ Title: "Atualização cumulativa 2026-12", Size: 5e8, Driver: false, Reboot: true }], error: "",
      drivers: [{ DeviceName: "Realtek PCIe GbE", Manufacturer: "Realtek", DriverVersion: "10.1.2", Date: "2019-03-01" }] }, T(2600));
  };
  M.repair = (k) => { emit("health:log", "Verificando 20%", T(300)); emit("health:log", "Verificando 100%", T(900)); emit("health:repair_done", true, T(1000)); return k === "dns"; };

  // ---------------------------------------------------------- Processos
  M.proc_list = () => ({ rows: Array.from({ length: N(60) }, (_, i) => ({ key: "p" + i, name: nm("processo" + i + ".exe", i), count: 1 + (i % 4), ram: 3e8 / (i + 1) + Math.random() * 1e6,
    cpu: Math.random() * 10, protected: i % 7 === 0 })), ram_pct: 62, ram_used: 10e9, ram_total: 16e9, cpu_total: 18 });
  M.proc_close = () => ({ closed: 1, errors: [] });

  // ---------------------------------------------------------- Temperatura
  const cfg = { enabled: false, sound: true, overlay: "hot", warn: 80, limit: 90, crit: 98, tj: 100, cpu_name: "AMD Ryzen 5 5600X 6-Core Processor",
    curve: [[90, 80], [95, 60], [98, 40]], curve_set: false, modes: { gamer: "Gamer", careful: "Cuidadoso", very: "Bem cuidadoso" } };
  M.sec_state = () => (C().nullsec ? null : cfg);
  // como o _guard_loop: com a aba aberta manda sec:tick a cada 2 s (SIS.nosensor = sem leitura)
  let secT = 0, hist = [];
  M.sec_open = (on) => {
    clearInterval(secT);
    if (on) secT = setInterval(() => {
      const t = C().nosensor ? null : 60 + Math.random() * 25;
      hist = hist.concat([[t, t && t - 8, 4100]]).slice(-150);
      window.__emit && window.__emit("sec:tick", { cpu: t, gpu: t && t - 8, mhz: 4100, util: 30, state: t == null ? "nosensor" : t > 80 ? "warn" : "ok",
        throttled: false, cur_max: 100, enabled: cfg.enabled, history: hist });
    }, 2000 * (window.__API_SLOW || 1));
    return true;
  };
  M.sec_save = (p) => { Object.assign(cfg, p); return { ok: true, ...cfg }; };
  M.sec_preset = () => ({ ok: true, ...cfg });
  M.sec_suggest = () => emit("sec:cfg", { ok: true, ...cfg }, T(800));
  M.sec_import = () => ({ ok: false });
  M.sec_events = { events: [["2026-12-10 21:03:11", "warn", "CPU a 82°C"], ["2026-12-10 21:05:40", "hot", "Clock limitado a 80%"]], hot7: 3 };
  M.sec_procs = [{ name: "jogo.exe", cpu: 42.1 }, { name: "chrome.exe", cpu: 8.3 }];

  // ---------------------------------------------------------- Energia e clock
  M.power_info = { plans: [{ guid: "a1", name: "Equilibrado", active: true }, { guid: "b2", name: "Alto desempenho", active: false }], battery: false };
  M.power_set = true; M.power_quick = true; M.power_timeouts = true;
  M.clock_info = () => emit("perf:clock", { name: "AMD Ryzen 5 5600X 6-Core Processor", base: 3701, threads: 12, snap: { min: 5, max: 100, boost: 1, freq: 0 },
    presets: { "🧊 Frio e silencioso": [5, 70, 0, 0], "⚖ Normal": [5, 100, 1, 0], "🔥 Turbo total": [100, 100, 2, 0] },
    boost_modes: { "Desligado (sem turbo)": 0, "Normal": 1, "Agressivo": 2 } }, T(700));
  M.clock_apply = true;
  M.clock_live = () => ({ mhz: 4150, util: 23 });
})();
