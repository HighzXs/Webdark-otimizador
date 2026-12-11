// Memória, Rede, BIOS, Modo game e Ajuda. Formatos copiados do que webapi.py e os módulos devolvem
// (mem.py, memwatch.py, netopt.py, hwcheck.py, gamemode.py). Cenários: mude window.HWS num roteiro, por exemplo
//   await page.evaluate(() => Object.assign(HWS, { ram: "full", hw: "empty", gm: "game", fail: { net_scan: true } }))
// ram: "ok" | "full" (100%) | "nopdh" (sem contadores)   net: "ok" | "empty" | "huge" (1 GB/s) | "zero"
// hw: "desk" | "laptop" | "empty" (hwcheck._empty) | "never" (nunca responde)   gm: "off" | "on" | "game" | "empty"
// fail: { metodo: true } faz o método levantar erro (como uma exceção do Python); nulls: { metodo: true } devolve null.
(() => {
  const H = (window.HWS = { ram: "ok", net: "ok", hw: "desk", gm: "off", admin: false, fail: {}, nulls: {} });
  const GB = 1073741824, MB = 1048576, now = () => Date.now() / 1000;
  const guard = (name, fn) => (...a) => {
    if (H.fail[name]) throw new Error("Falha simulada em " + name);
    if (H.nulls[name]) return null;
    return fn(...a);
  };
  const M = {};

  // ------------------------------------------------------------------ memória
  function ramNow() {
    const T = 16 * GB;
    const pct = H.ram === "full" ? 100 : 63.4;
    const avail = Math.round(T * (1 - pct / 100));
    const detail = H.ram === "nopdh" ? { pdh: false } : {
      total: T, avail, used: T - avail, percent: pct, avail_pct: 100 - pct,
      standby: H.ram === "full" ? 0 : 3.1 * GB, free: H.ram === "full" ? 0 : 1.4 * GB, modified: 120 * MB,
      compressed: H.ram === "full" ? 2.2 * GB : 410 * MB, commit: H.ram === "full" ? 31 * GB : 14.2 * GB, commit_limit: 32 * GB,
      commit_pct: H.ram === "full" ? 97 : 44.4, hard_faults: H.ram === "full" ? 4200 : 12, pf_usage: 3.1,
      level: H.ram === "full" ? "critica" : "ok", pdh: true };
    const top = [["chrome.exe", 2.4 * GB, 31], ["discord.exe", 610 * MB, 6], ["msmpeng.exe", 380 * MB, 1], ["explorer.exe", 210 * MB, 1],
      ["um-programa-com-nome-muito-comprido-mesmo-de-verdade.exe", 190 * MB, 2], ["spotify.exe", 180 * MB, 5]]
      .map(([name, rss, count]) => ({ name, rss, private: rss * 0.8, count, windows: /msmpeng|explorer/.test(name) }));
    const groups = [{ id: "chrome", label: "Google Chrome", kind: "Navegador", count: 31, rss: 2.4 * GB, can_freeze: true, freeze_warn: "abas e downloads param", foreground: true, frozen: null },
      { id: "discord", label: "Discord", kind: "Launcher", count: 6, rss: 610 * MB, can_freeze: true, freeze_warn: "você sai do chat de voz", foreground: false, frozen: { left: 1500 } }];
    return { ram: { total: T, avail, percent: pct }, groups, detail, top };
  }
  M.mem_scan = guard("mem_scan", ramNow);
  M.mem_groups = guard("mem_groups", ramNow);
  M.mem_alternatives = guard("mem_alternatives", () => [
    { id: "mem:chrome.exe", exe: "chrome.exe", name: "Google Chrome", ram_mb: 2400, running: true, note: "Cada aba é um processo.",
      alts: [{ name: "Brave", url: "https://brave.com", why: "Bloqueia anúncios" }, { name: "Firefox", url: "https://firefox.com", why: "Menos RAM" }] }]);
  M.mem_deep = guard("mem_deep", () => {
    emit("mem:deep", { pagefile: { ram_gb: 16, drive: "C:", free_mb: 120000, auto: H.ram !== "full", set: H.ram === "full" ? [{ Name: "C:\\pagefile.sys", InitialSize: 512, MaximumSize: 1024 }] : [],
      use: [{ Name: "C:\\pagefile.sys", AllocatedBaseSize: 2432, CurrentUsage: 310, PeakUsage: 900 }] },
      mmagent: H.admin ? { compression: H.ram !== "full", combining: true } : null, admin: H.admin }, 1500);
    return null;
  });
  M.mem_history = guard("mem_history", () => ({
    events: H.ram === "full" ? Array.from({ length: 9 }, (_, i) => ({ start: now() - 3600 * (i + 1) * 5, end: now() - 3600 * (i + 1) * 5 + 600, level: i % 2 ? "alta" : "critica",
      min_avail_pct: 3.2, min_avail: 500 * MB, max_commit_pct: 95, max_faults: 3000, game: i % 3 ? "Cyberpunk 2077" : null,
      top: [{ name: "chrome.exe", rss: 3 * GB }, { name: "Cyberpunk2077.exe", rss: 9 * GB }] })) : [],
    now: H.ram === "full" ? { start: now() - 300, end: null, level: "critica", min_avail_pct: 0, min_avail: 0, max_commit_pct: 99, top: [] } : null,
    leaks: H.ram === "full" ? [{ name: "chrome.exe", from: 800 * MB, to: 2.9 * GB, minutes: 95, per_hour: 1.3 * GB }] : [],
    watching: true, tracked_minutes: H.ram === "full" ? 120 : 12, auto: { count: 2, freed: 1.5 * GB, last: null } }));
  M.mem_history_clear = { ok: true, msg: "Histórico apagado." };
  M.mem_free_options = guard("mem_free_options", () => ({
    actions: [["working_sets", "Esvaziar a memória dos programas"], ["system_ws", "Esvaziar o cache do sistema"], ["modified", "Gravar a lista modificada"],
      ["standby_low", "Esvaziar o cache de baixa prioridade"], ["standby", "Esvaziar todo o cache (lista de espera)"]].map(([id, name]) => ({ id, name, desc: "O que faz: " + name.toLowerCase() + "." })),
    presets: { leve: ["modified", "standby_low"], jogo: ["modified", "standby"], tudo: ["working_sets", "system_ws", "modified", "standby_low", "standby"] },
    auto: { on: false, free_mb: 1024, game_only: true }, admin: H.admin }));
  M.mem_free = guard("mem_free", (acts) => {
    if (!H.admin) return { ok: false, msg: "Precisa de administrador. Use “Reabrir como administrador”." };
    emit("mem:freed", { ok: true, freed: 900 * MB, msg: "Liberei 900 MB (2 de 2 etapas).", steps: (acts || []).map((id) => ({ id, name: id, ok: true, freed: 450 * MB })) }, 3000);
    return { ok: true };
  });
  M.mem_free_auto_set = (on) => (on && !H.admin ? { ok: false, msg: "Precisa de administrador. Use “Reabrir como administrador”." } : { ok: true, msg: on ? "Liberar sozinho ligado." : "Liberar sozinho desligado." });
  M.mem_mmagent_enable = { ok: true, msg: "Compressão de memória ligada." };
  M.mem_pagefile_auto = () => (H.admin ? { ok: true, msg: "Pronto. Reinicie o PC." } : { ok: false, msg: "Precisa de administrador. Use “Reabrir como administrador”." });
  M.mem_freeze = (gid, m) => ({ ok: true, msg: `Congelado por ${m} min.` });
  M.mem_unfreeze = { ok: true, msg: "Descongelado." };
  M.rec_open_alt = true;

  // ------------------------------------------------------------------ rede
  let bytes = [5e9, 1e9];
  M.net_rate = guard("net_rate", () => {
    const step = H.net === "huge" ? [1.2 * GB, 300 * MB] : H.net === "zero" ? [0, 0] : [Math.random() * 4 * MB, Math.random() * 300 * 1024];
    bytes = [bytes[0] + step[0], bytes[1] + step[1]];
    if (H.net === "empty") return { t: now(), recv: 0, sent: 0, nics: {} };
    return { t: now(), recv: bytes[0], sent: bytes[1], nics: { "Wi-Fi": [...bytes] } };
  });
  M.net_top = guard("net_top", () => (H.net === "empty" ? { admin: false, mode: "conn", rows: [], note: "Não consegui ler a rede por app agora (erro)." }
    : H.admin ? { admin: true, mode: "etw", total: [0, 0], note: "", rows: [{ name: "steam.exe", label: "Steam", down: H.net === "huge" ? 1.1 * GB : 3.2 * MB, up: 20000, conns: 12 },
      { name: "chrome.exe", label: "Google Chrome", down: 210000, up: 30000, conns: 40 }, { name: "um_app_com_nome_enorme_que_nao_cabe_na_linha.exe", label: "um_app_com_nome_enorme_que_nao_cabe_na_linha.exe", down: 0, up: 100, conns: 1 }] }
    : { admin: false, mode: "conn", note: "Sem administrador o Windows não mostra quanto cada app baixa e envia: a lista mostra quantas conexões cada app tem abertas.",
      rows: [{ name: "chrome.exe", label: "Google Chrome", down: null, up: null, conns: 42 }, { name: "discord.exe", label: "Discord", down: null, up: null, conns: 9 }] }));
  M.net_scan = guard("net_scan", () => (H.net === "empty"
    ? { adapters: [], wifi: { status: "none" }, txpower: [], delivery: { p2p_off: false, cap: 0 }, limits: [], dns_now: [] }
    : { adapters: [{ Name: "Wi-Fi", InterfaceDescription: "Intel(R) Wi-Fi 6 AX201 160MHz", Status: "Up", LinkSpeed: "866.7 Mbps", PhysicalMediaType: "Native 802.11" },
      { Name: "Ethernet", InterfaceDescription: "Realtek PCIe GbE Family Controller", Status: "Disconnected", LinkSpeed: "0 bps", PhysicalMediaType: "802.3" }],
    wifi: H.admin ? { status: "ok", ssid: "CasaNet_5G", signal: 38, rx: 866, tx: 866, radio: "802.11ax (Wi-Fi 6)" } : { status: "blocked" },
    txpower: [{ Name: "Wi-Fi", DisplayName: "Transmit Power", DisplayValue: "Lowest", DefaultDisplayValue: "Highest", RegistryKeyword: "TxPower" }],
    delivery: { p2p_off: false, cap: 25 }, limits: [{ Name: "WebDark - discord.exe", AppPathNameMatchCondition: "discord.exe", ThrottleRateActionBitsPerSecond: 2097152 }],
    dns_now: [{ index: 12, name: "Wi-Fi", servers: ["192.168.0.1"] }] }));
  M.net_dns_test = guard("net_dns_test", () => {
    const names = [["Cloudflare", "1.1.1.1", "1.0.0.1", 11], ["Google", "8.8.8.8", "8.8.4.4", 19], ["Quad9", "9.9.9.9", "149.112.112.112", null], ["Atual (192.168.0.1)", "192.168.0.1", "", 2000]];
    names.forEach((_, i) => emit("net:dns_progress", { n: i + 1, total: names.length }, 400 * (i + 1)));
    emit("net:dns", { current: [], results: names.map(([name, primary, secondary, ms], i) => ({ name, primary, secondary, ms: H.net === "empty" ? null : ms,
      fail: ms === null ? 3 : 0, note: i === 3 ? "O que o seu PC usa agora" : "Rápido e com privacidade", kind: i === 3 ? "current" : "list", in_use: i === 3 }))
      .sort((a, b) => (a.ms === null) - (b.ms === null) || a.ms - b.ms) }, 2000);
    return null;
  });
  const needAdm = () => (H.admin ? null : { ok: false, msg: "Precisa de administrador. Use “Reabrir como administrador”." });
  M.net_dns_set = () => needAdm() || { ok: true, msg: "DNS trocado." };
  M.net_dns_reset = () => needAdm() || { ok: true, msg: "DNS no automático." };
  M.net_tx_reset = () => needAdm() || { ok: true, msg: "Potência no padrão." };
  M.net_delivery_set = (p, c) => needAdm() || { ok: true, msg: "Pronto.", p2p_off: !!p, cap: c || 0 };
  M.net_apps = guard("net_apps", () => (H.net === "empty" ? [] : [{ name: "chrome.exe", conns: 41, hosts: 18, mem: 2.4 * GB }, { name: "discord.exe", conns: 1, hosts: 1, mem: 600 * MB }]));
  M.net_limit = (app) => needAdm() || { ok: true, msg: "Limite aplicado.", limits: [{ Name: "WebDark - " + app, AppPathNameMatchCondition: app, ThrottleRateActionBitsPerSecond: 2097152 }] };
  M.net_unlimit = () => needAdm() || { ok: true, msg: "Limite removido.", limits: [] };
  M.net_drivers = guard("net_drivers", () => { emit("net:drivers", H.net === "empty" ? [] : [{ DeviceName: "Intel(R) Wi-Fi 6 AX201 160MHz", Manufacturer: "Intel Corporation", DriverVersion: "22.150.0.3", date: "2021-03-01", age: 5.8 },
    { DeviceName: "Realtek PCIe GbE Family Controller", Manufacturer: "Realtek", DriverVersion: "10.68", date: "2025-02-10", age: 1.8 }], 2500); return null; });
  M.net_driver_updates = guard("net_driver_updates", () => { emit("net:drvupd", H.net === "empty" ? { updates: [], error: "0x80240438", total: 0 } : { updates: [{ Title: "Intel - Net - 23.10.0.8", Size: 34 * MB, Driver: true }], error: "", total: 3 }, 4000); return null; });
  M.net_open = true;
  M.net_driver_search = null;
  M.net_repair = (kind) => {
    if (kind !== "renew" && !H.admin) return false;
    ["Windows IP Configuration", "ipconfig /release... ok", "ipconfig /renew... ok", "ipconfig /flushdns... ok"].forEach((l, i) => emit("net:log", l, 500 * (i + 1)));
    emit("net:repair_done", null, 2600);
    return true;
  };

  // ------------------------------------------------------------------ BIOS
  function hwData() {
    if (H.hw === "empty") return { board: { maker: "", model: "" }, bios: { vendor: "", version: "", date: "", mode: "", secure_boot: null, tpm: { present: null, version: "" } },
      cpu: { name: "", cores: 0, threads: 0, max_mhz: 0, virt: null }, ram: { total: 0, slots: 0, modules: [] }, gpus: [], disks: [], rebar: null, laptop: false };
    const lap = H.hw === "laptop";
    return {
      board: lap ? { maker: "Avell High Performance", model: "Avell G1555 MUV" } : { maker: "ASUSTeK COMPUTER INC.", model: "TUF GAMING B550M-PLUS (WI-FI)" },
      bios: { vendor: "American Megatrends Inc.", version: "3405", date: "2021-02-03", mode: "UEFI", secure_boot: false, tpm: { present: true, version: "2.0" } },
      cpu: { name: "AMD Ryzen 5 5600X 6-Core Processor", cores: 6, threads: 12, max_mhz: 3701, virt: true },
      ram: { total: 16 * GB, slots: lap ? 2 : 4, modules: [{ slot: "DIMM_A2", size: 8 * GB, speed: 3200, configured: 2133, type: "DDR4" }, { slot: "DIMM_B2", size: 8 * GB, speed: 3200, configured: 2133, type: "DDR4" }] },
      gpus: [{ name: "NVIDIA GeForce RTX 3060", vram: 12 * GB, driver: "31.0.15.3699", driver_date: "2023-08-01" }],
      disks: [{ name: "Kingston NV2 1TB", media: "SSD", bus: "NVMe", size: 1000 * 1e9, system: true }, { name: "ST1000DM010-2EP102", media: "HDD", bus: "SATA", size: 1000 * 1e9, system: false }],
      rebar: false, laptop: lap };
  }
  let hwCache = null;
  M.hw_scan = guard("hw_scan", (fresh) => {
    if (hwCache && !fresh) emit("hw:state", hwCache);
    if (H.hw !== "never") emit("hw:state", (hwCache = hwData()), 3000);
    return null;
  });
  M.hw_save_report = { ok: true, path: "C:\\Users\\voce\\Desktop\\WebDark - hardware e BIOS.txt" };
  M.bios_reboot = false;

  // ------------------------------------------------------------------ Modo game
  const gm = { on: false, rules: {}, opts: { power: true, lean: true }, log: [] };
  const note = (msg) => { gm.log.unshift({ t: now(), msg }); gm.log = gm.log.slice(0, 20); };   // como o deque do Python: o mais novo primeiro
  function gmState() {
    if (H.gm === "empty") return { on: gm.on, admin: H.admin, active: false, game: null, opts: gm.opts, power: null, lean: false, freed_mb: 0, apps: [], log: gm.log };
    const game = H.gm === "game" && gm.on;
    const proc = (n, role, mb, st = "kept") => Array.from({ length: n }, (_, i) => ({ pid: 1000 + Math.round(mb) + i, role, mb, state: st }));
    const apps = [
      { id: "chrome", label: "Google Chrome", kind: "Navegador", running: true, on_screen: false, audio: "", rule: gm.rules.chrome || "auto", state: game ? "partial" : "idle", warn: "abas e downloads param",
        ram_mb: 2450, freeable_mb: 1800, frozen_until: null, procs: [...proc(1, "main", 210), ...proc(24, "renderer", 70, game ? "suspended" : "kept"), ...proc(1, "gpu-process", 300), ...proc(3, "extension", 40)] },
      { id: "discord", label: "Discord", kind: "Launcher", running: true, on_screen: false, audio: "call", rule: gm.rules.discord || "auto", state: game ? "light" : "idle", warn: "você sai do chat de voz e não recebe mensagens",
        ram_mb: 610, freeable_mb: 300, frozen_until: null, procs: [...proc(1, "main", 120), ...proc(1, "voice", 90), ...proc(1, "renderer", 300, game ? "light" : "kept"), ...proc(1, "gpu", 100)] },
      { id: "spotify", label: "Spotify", kind: "Launcher", running: true, on_screen: true, audio: "playing", rule: gm.rules.spotify || "keep", state: "idle", warn: "a música para",
        ram_mb: 350, freeable_mb: 0, frozen_until: now() + 1500, procs: proc(4, "renderer", 85) },
      { id: "steam", label: "Steam (janelas e loja)", kind: "Launcher", running: false, on_screen: false, audio: "", rule: "auto", state: "idle", warn: null, ram_mb: 0, freeable_mb: 0, frozen_until: null, procs: [] },
      { id: "firefox", label: "Firefox", kind: "Navegador", running: false, on_screen: false, audio: "", rule: gm.rules.firefox || "auto", state: "idle", warn: null, ram_mb: 0, freeable_mb: 0, frozen_until: null, procs: [] },
    ];
    return { on: gm.on, admin: H.admin, active: game, opts: { ...gm.opts }, power: game && gm.opts.power ? "Alto desempenho" : null, lean: game && gm.opts.lean,
      game: game ? { name: "Counter-Strike 2", exe: "cs2.exe", since: now() - 754 } : null, freed_mb: game ? 2140 : 0, apps, log: gm.log };
  }
  M.gm_state = guard("gm_state", gmState);
  M.gm_set = guard("gm_set", (on) => { gm.on = !!on; note(on ? "Modo game ligado." : "Modo game desligado."); return gmState(); });
  M.gm_rule = guard("gm_rule", (id, r) => { if (id !== "steam") gm.rules[id] = r; return gmState(); });
  M.gm_opt = guard("gm_opt", (k, on) => { gm.opts[k] = !!on; note(`${k}: ${on ? "ligado" : "desligado"}.`); return gmState(); });
  M.gm_preview = guard("gm_preview", () => ({ apps: gmState().apps.filter((a) => a.running).map((a) => ({ id: a.id, label: a.label, gain_mb: a.freeable_mb,
    why: a.audio === "call" ? "Em chamada: a voz fica." : "", plan: a.procs.map((p) => ({ pid: p.pid, role: p.role, mb: p.mb, action: p.role === "renderer" ? "suspend" : p.role === "voice" ? "keep" : "light" })) })) }));

  // ------------------------------------------------------------------ Ajuda
  M.help_state = { done: ["quick"] };
  M.help_save = true;
  M.relaunch_admin = null;

  Object.assign(window.MOCK, M);
})();
