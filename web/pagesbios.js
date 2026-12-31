// Tela Hardware e BIOS: só lê e explica. Nunca muda nada na BIOS.
// Abas: Leituras (placa, desenho da placa com os dados reais, nota, conferências) e Passo a passo (como ajustar na BIOS, por fabricante).
// Dados: api.hw_scan() -> evento hw:state (hwcheck.read() no Python). As conferências (checks) são montadas aqui.
const HW = (() => {
  const S = { data: null, loading: false, focus: null, again: false };
  const W = workWait({ id: "hwwait", title: "Lendo a placa, a BIOS e as peças", rows: 4,
    sub: "Placa-mãe, BIOS, Secure Boot e TPM, processador, pentes de memória, placa de vídeo e discos. Só leitura.",
    slow: "Essa leitura passa pelo WMI do Windows, que às vezes demora até uns 20 segundos.",
    steps: [["", "Perguntando ao Windows (WMI) pelo hardware"]] });
  const DAY = 86400000;
  const ageDays = (d) => (d ? Math.floor((Date.now() - new Date(d + "T12:00:00").getTime()) / DAY) : null);
  const dt = (d) => (d ? d.split("-").reverse().join("/") : "");
  const gb = (b) => (b ? fmt(b) : "");
  const mainGpu = (d) => { const g = d.gpus || []; return g.find((x) => /nvidia|geforce|radeon|\brx ?\d|\barc\b/i.test(x.name)) || [...g].sort((a, b) => (b.vram || 0) - (a.vram || 0))[0]; };
  // placas que usam Resizable BAR: RTX 30 em diante, RX 6000 em diante, Intel Arc
  const rebarCard = (n) => /rtx\s*(3|4|5)0\d0|rx\s*[6-9]\d{3}|\barc\b/i.test(n || "");

  // ---- fabricante da placa: tecla da BIOS e onde fica cada opção
  function maker() {
    const m = ((S.data && S.data.board.maker) || "").toLowerCase();
    if (/asus/.test(m)) return "asus";
    if (/micro-star|msi/.test(m)) return "msi";
    if (/gigabyte/.test(m)) return "gigabyte";
    if (/asrock/.test(m)) return "asrock";
    if (/dell/.test(m)) return "dell";
    if (/lenovo/.test(m)) return "lenovo";
    if (/hewlett|^hp/.test(m)) return "hp";
    if (/acer/.test(m)) return "acer";
    if (/avell|clevo/.test(m)) return "avell";
    return "";
  }
  const boardName = (d) => {
    const mk = NAME[maker()] || d.board.maker || "", md = d.board.model || "";
    return mk && md.toLowerCase().startsWith(mk.toLowerCase()) ? md : [mk, md].filter(Boolean).join(" ");   // "Avell G1555", não "Avell Avell G1555"
  };
  const KEY = { asus: "Del ou F2", msi: "Del", gigabyte: "Del", asrock: "F2 ou Del", dell: "F2", lenovo: "F1 ou F2", hp: "F10", acer: "F2", avell: "F2" };
  const NAME = { asus: "ASUS", msi: "MSI", gigabyte: "Gigabyte", asrock: "ASRock", dell: "Dell", lenovo: "Lenovo", hp: "HP", acer: "Acer", avell: "Avell" };

  // ---- conferências: grupo, título, valor, situação (ok, adjust, info, unknown) e explicação
  function checks() {
    const d = S.data;
    if (!d) return [];
    const out = [], add = (key, group, title, value, status, desc) => out.push({ key, group, title, value, status, desc });
    const mods = d.ram.modules || [], conf = mods.length ? Math.min(...mods.map((m) => m.configured || m.speed || 0)) : 0;
    const rated = mods.length ? Math.max(...mods.map((m) => m.speed || 0)) : 0, type = (mods[0] || {}).type || "";
    const base = { DDR3: 1600, DDR4: 2666, DDR5: 4800 }[type];

    // Processador e memória
    add("cpu", "Processador e memória", "Processador", d.cpu.name || "Não consegui ler", "info",
      d.cpu.cores ? `${d.cpu.cores} núcleos, ${d.cpu.threads} threads${d.cpu.max_mhz ? `, até ${(d.cpu.max_mhz / 1000).toFixed(1).replace(".", ",")} GHz` : ""}.` : "");
    if (d.laptop && conf) add("xmp", "Processador e memória", "Velocidade da memória", `${conf} MT/s`, "info",
      "Em notebook a memória roda na velocidade que o fabricante definiu; a BIOS não tem XMP nem EXPO.");
    else if (!conf) add("xmp", "Processador e memória", "Perfil de memória (XMP / EXPO)", "Sem leitura", "unknown", "Não consegui ler a velocidade da memória.");
    else if (rated > conf || (base && conf <= base))
      add("xmp", "Processador e memória", "Perfil de memória (XMP / EXPO)", `${conf} MT/s`, "adjust",
        rated > conf ? `A memória aceita ${rated} MT/s, mas está rodando a ${conf}. Ligue o XMP (Intel) ou EXPO (AMD) na BIOS. Ajuda o FPS mínimo em jogos que dependem da CPU.`
          : `${conf} MT/s é a velocidade padrão de fábrica do ${type}. Se o seu kit é vendido como mais rápido (3200, 3600, 6000…), ligue o XMP ou EXPO na BIOS.`);
    else add("xmp", "Processador e memória", "Perfil de memória (XMP / EXPO)", `${conf} MT/s`, "ok", "A memória já roda acima da velocidade padrão: o perfil XMP/EXPO parece ligado.");
    if (!mods.length) add("dual", "Processador e memória", "Canal duplo", "Sem leitura", "unknown", "Não consegui ler os pentes de memória.");
    else if (mods.length === 1) add("dual", "Processador e memória", "Canal duplo", "1 pente", "adjust", "Com um pente só, a memória roda em canal único. Dois pentes iguais costumam dar bem mais FPS mínimo.");
    else add("dual", "Processador e memória", "Canal duplo", `${mods.length} pentes`, "ok", "Dois ou mais pentes: canal duplo. Confira no manual se estão nos slots indicados (quase sempre A2 e B2).");
    if (d.limit) add("limit", "Processador e memória", "Limite do processador", d.limit.value, d.limit.status, d.limit.desc);
    add("virt", "Processador e memória", "Virtualização (VT-x / AMD-V)", d.cpu.virt === null ? "Sem leitura" : d.cpu.virt ? "Ligada" : "Desligada", "info",
      "Só precisa para máquina virtual, WSL ou emulador de Android. Não muda o FPS.");

    // Vídeo e armazenamento
    const gpu = mainGpu(d);
    if (gpu) {
      add("gpu", "Vídeo e armazenamento", "Placa de vídeo", gpu.name, "info", gpu.vram ? `${gb(gpu.vram)} de memória de vídeo.` : "");
      const age = ageDays(gpu.driver_date);
      if (age === null) add("driver", "Vídeo e armazenamento", "Driver de vídeo", gpu.driver || "Sem leitura", "unknown", "Não consegui ler a data do driver.");
      else if (age > 180) add("driver", "Vídeo e armazenamento", "Driver de vídeo", dt(gpu.driver_date), "adjust", `O driver tem ${Math.floor(age / 30)} meses. Drivers novos trazem correções e ganhos em jogos recentes.`);
      else add("driver", "Vídeo e armazenamento", "Driver de vídeo", dt(gpu.driver_date), "ok", "Driver dos últimos 6 meses.");
    }
    if (d.rebar !== true && (d.laptop || (gpu && !rebarCard(gpu.name)))) add("rebar", "Vídeo e armazenamento", "Resizable BAR", "Não se aplica", "info",
      d.laptop ? "Em notebook isso depende do fabricante e quase nunca aparece na BIOS." : "A sua placa de vídeo não usa Resizable BAR (só RTX 30, RX 6000, Intel Arc ou mais novas).");
    else if (d.rebar === null || d.rebar === undefined) add("rebar", "Vídeo e armazenamento", "Resizable BAR", "Sem leitura", "unknown",
      "O Windows não mostra isso sem a ferramenta da placa. Confira no painel da NVIDIA (Ajuda, Informações do sistema) ou no AMD Software.");
    else add("rebar", "Vídeo e armazenamento", "Resizable BAR", d.rebar ? "Ligado" : "Desligado", d.rebar ? "ok" : "adjust",
      d.rebar ? "A CPU acessa a memória de vídeo inteira de uma vez." : "Ligue Above 4G Decoding e Resizable BAR na BIOS. Ganho de alguns % em jogos novos, com placa RTX 30, RX 6000 ou mais nova.");
    const sys = (d.disks || []).find((x) => x.system);
    if (sys) add("disk", "Vídeo e armazenamento", "Disco do Windows", sys.name, sys.media === "HDD" ? "adjust" : sys.media === "SSD" ? "ok" : "info",
      sys.media === "HDD" ? "O Windows está num HD. Tudo abre e carrega mais devagar; um SSD é a troca com melhor custo-benefício."
        : `${sys.media || "Disco"}${sys.bus ? " " + sys.bus : ""}, ${gb(sys.size)}.`);

    const c = d.cpu;
    if (c.cores) add("smt", "Processador e memória", "Hyper-Threading / SMT", c.threads > c.cores ? "Ligado" : "Desligado ou não tem",
      c.threads > c.cores ? "ok" : "info", c.threads > c.cores ? "" : "Alguns processadores não têm. Se o seu tem, procure Hyper-Threading (Intel) ou SMT (AMD) na BIOS.");
    if (c.enabled && c.cores) add("cores", "Processador e memória", "Núcleos ativos", `${c.enabled} de ${c.cores}`,
      c.enabled < c.cores ? "adjust" : "ok", c.enabled < c.cores ? "Há núcleos desligados. Na BIOS, procure Active Processor Cores e escolha All." : "");

    if (d.post_ms > 0) add("post", "Informações", "Tempo da BIOS ao ligar", `${(d.post_ms / 1000).toFixed(1).replace(".", ",")} s`, "info",
      d.post_ms > 15000 ? "A BIOS demora para chamar o Windows. Ligar o Fast Boot nela costuma encurtar." : "O tempo antes de o Windows começar a carregar.");

    // Firmware e segurança
    const b = d.bios;
    add("mode", "Firmware e segurança", "Modo da BIOS", b.mode || "Sem leitura", b.mode === "UEFI" ? "ok" : b.mode === "Legacy" ? "adjust" : "unknown",
      b.mode === "UEFI" ? "Modo moderno. Permite Secure Boot e Resizable BAR." : b.mode === "Legacy" ? "Modo antigo (Legacy/CSM). Sem UEFI não dá para ligar Secure Boot nem Resizable BAR. Mudar exige cuidado." : "");
    add("secure", "Firmware e segurança", "Secure Boot", b.secure_boot === null ? "Sem leitura" : b.secure_boot ? "Ligado" : "Desligado",
      b.secure_boot === null ? "unknown" : b.secure_boot ? "ok" : "adjust",
      b.secure_boot === false ? "Alguns jogos com anti-cheat (Valorant no Windows 11, Battlefield 6, Call of Duty) exigem o Secure Boot ligado." : "Exigido por alguns anti-cheats de jogos online.");
    const tpm = b.tpm || {};
    add("tpm", "Firmware e segurança", "TPM", tpm.present === null || tpm.present === undefined ? "Sem leitura" : tpm.present ? `Versão ${tpm.version || "?"}` : "Desligado",
      tpm.present === null || tpm.present === undefined ? "unknown" : tpm.present && /^2/.test(tpm.version || "") ? "ok" : "adjust",
      tpm.present === null || tpm.present === undefined ? (isAdminNow() ? "O Windows não respondeu sobre o TPM." : "Precisa de administrador para ler.")
        : tpm.present ? "Exigido pelo Windows 11 e pelo anti-cheat do Valorant." : "Ligue o fTPM (AMD) ou PTT (Intel) na BIOS. Exigido pelo Windows 11 e pelo Valorant.");

    // Informações
    add("board", "Informações", d.laptop ? "Modelo" : "Placa-mãe", boardName(d) || "Sem leitura", "info", "");
    const age = ageDays(b.date);
    add("bios", "Informações", "Versão da BIOS", [b.version, dt(b.date)].filter(Boolean).join(" · ") || "Sem leitura", "info",
      age > 730 ? "A BIOS tem mais de 2 anos. Atualizar pode trazer correções e suporte a memória nova, mas tem risco: só faça pelo site do fabricante da placa." : "");
    add("ram", "Informações", "Memória", gb(d.ram.total) || "Sem leitura", "info",
      [d.ram.slots ? `${mods.length} de ${d.ram.slots} slots ocupados` : `${mods.length} pentes`, type].filter(Boolean).join(", ") + ".");
    return out;
  }

  // ---- desenho da placa com os dados lidos
  // Como um esquema de placa: as peças ligadas por trilhas (linhas retas com curvas suaves e vias nas pontas), em feixes:
  // CPU-memória, CPU-placa de vídeo (PCIe), CPU-chipset, chipset-BIOS (SPI) e chipset-discos (M.2 e SATA).
  // Só desenha o que existe. Peça com conferência pendente (Ajustar) fica com contorno e trilha em --care.
  // Um pulso discreto corre pelas trilhas (.pulse no CSS; some com "reduzir movimento").
  const isDiscrete = (g) => {
    const n = (g && g.name) || "";
    if (/nvidia|geforce|quadro|\brtx\b|\bgtx\b/i.test(n) || /\barc(\(tm\))?\s*[ab]\d/i.test(n)) return true;
    return /radeon/i.test(n) && /\brx\b|\bpro\b|\br[579]\b|\bhd\b|\bvii\b/i.test(n);   // "AMD Radeon(TM) Graphics" é a integrada
  };
  // canais de memória pelos nomes dos slots (ChannelA-DIMM0, DIMM_A2, A1…); sem nome legível: dois pentes ou mais = canal duplo
  const channels = (mods) => {
    const ch = mods.map((m) => (/channel\s*([a-h])\b|channel([a-h])|dimm[\s_-]*([a-h])\d|^([a-h])\d/i.exec(m.slot || "") || []).slice(1).find(Boolean));
    return ch.every(Boolean) && ch.length ? new Set(ch.map((c) => c.toUpperCase())).size : Math.min(mods.length, 2);
  };
  const f1 = (n) => +n.toFixed(1);
  // pontos (só ângulos retos) -> caminho com cantos arredondados; rs = raio de cada canto
  const roundPath = (pts, rs) => {
    let p = `M${f1(pts[0][0])} ${f1(pts[0][1])}`;
    for (let i = 1; i < pts.length - 1; i++) {
      const [px, py] = pts[i - 1], [cx, cy] = pts[i], [nx, ny] = pts[i + 1];
      const l1 = Math.hypot(cx - px, cy - py) || 1, l2 = Math.hypot(nx - cx, ny - cy) || 1, r = Math.max(0, Math.min(rs[i - 1], l1 / 2, l2 / 2));
      p += ` L${f1(cx - ((cx - px) / l1) * r)} ${f1(cy - ((cy - py) / l1) * r)} Q${f1(cx)} ${f1(cy)} ${f1(cx + ((nx - cx) / l2) * r)} ${f1(cy + ((ny - cy) / l2) * r)}`;
    }
    const [lx, ly] = pts[pts.length - 1];
    return p + ` L${f1(lx)} ${f1(ly)}`;
  };
  let pulseN = 0;
  // feixe de n trilhas paralelas (espaço s) seguindo a linha central; cls: "" | "off" (peça ausente) | "care"
  function bus(pts, n, s, r, cls, vias = "both") {
    const dir = pts.slice(1).map((p, i) => { const dx = p[0] - pts[i][0], dy = p[1] - pts[i][1], l = Math.hypot(dx, dy) || 1; return [dx / l, dy / l]; });
    const nrm = (d) => [-d[1], d[0]];
    let out = "";
    for (let i = 0; i < n; i++) {
      const o = (i - (n - 1) / 2) * s, rs = [];
      const q = pts.map((p, k) => {
        if (k === 0) { const m = nrm(dir[0]); return [p[0] + o * m[0], p[1] + o * m[1]]; }
        if (k === pts.length - 1) { const m = nrm(dir[k - 1]); return [p[0] + o * m[0], p[1] + o * m[1]]; }
        const a = dir[k - 1], b = dir[k], ma = nrm(a), mb = nrm(b);
        rs.push(Math.max(1.5, r - o * (a[0] * b[1] - a[1] * b[0])));         // por dentro da curva o raio é menor
        return [p[0] + o * (ma[0] + mb[0]), p[1] + o * (ma[1] + mb[1])];
      });
      const d = roundPath(q, rs), first = dir[0], last = dir[dir.length - 1], end = q[q.length - 1];
      out += `<path class="tr ${cls}" d="${d}"/>`;
      if (cls !== "off") {
        const k = pulseN++, dur = 4.6 + ((k * 0.37) % 1) * 2.4;
        out += `<path class="pulse ${cls}" d="${d}" pathLength="100" style="animation-duration:${dur.toFixed(2)}s;animation-delay:-${(((k * 0.618) % 1) * dur).toFixed(2)}s"/>`;
      }
      if (vias === "both" || vias === "start") out += `<circle class="via ${cls}" cx="${f1(q[0][0] + first[0] * 7)}" cy="${f1(q[0][1] + first[1] * 7)}" r="2.3"/>`;
      if (vias === "both" || vias === "end") out += `<circle class="via ${cls}" cx="${f1(end[0] - last[0] * 7)}" cy="${f1(end[1] - last[1] * 7)}" r="2.3"/>`;
    }
    return out;
  }

  function board() {
    const d = S.data, mods = d.ram.modules || [], slots = Math.min(8, Math.max(d.ram.slots || 0, mods.length, 2));
    const gpu = mainGpu(d), dgpu = isDiscrete(gpu) ? gpu : null, disks = d.disks || [];
    const nvme = disks.filter((x) => /nvme/i.test(x.bus)).slice(0, 3);
    const sata = disks.filter((x) => !/nvme|usb|sd|mmc/i.test(x.bus)).slice(0, Math.max(0, 6 - nvme.length)).slice(0, 4);
    const pend = new Set(checks().filter((c) => c.status === "adjust").map((c) => c.key)), any = (...k) => k.some((x) => pend.has(x));
    const t = (x, y, s, cls = "", anchor = "start") => `<text x="${x}" y="${y}" class="${cls}" text-anchor="${anchor}">${esc(s)}</text>`;
    const tip = (s) => `<title>${esc(s)}</title>`;
    const type = (mods[0] || {}).type || "", ch = channels(mods);
    const ramC = any("xmp", "dual") ? "care" : "", gpuC = dgpu && any("driver", "rebar") ? "care" : "", biosC = any("mode", "secure", "tpm") ? "care" : "";
    pulseN = 0;
    let tr = "", g = "";

    // posições (viewBox 720 x 360)
    const cpu = { x: 48, y: 56, s: 124 }, cx = cpu.x + cpu.s / 2, cy = cpu.y + cpu.s / 2, cb = cpu.y + cpu.s, cr = cpu.x + cpu.s;
    const sw = 16, gap = 12, x0 = 262, ramR = x0 + slots * (sw + gap) - gap, ramY = 44, ramH = 150;
    const chip = { x: 420, y: 214, w: 76, h: 60 }, chy = chip.y + chip.h / 2;
    const bios = { x: 590, y: 44, w: 72, h: 42 };
    const slotY = 272, devX = 574;

    // CPU -> memória: feixe passando por baixo de todos os slots
    tr += bus([[cr, cy], [ramR - 4, cy]], 6, 7, 0, mods.length ? ramC : "off", "start");
    g += t((cr + x0) / 2, cy - 30, mods.length ? `${type || "Memória"} · ${ch} ${ch === 1 ? "canal" : "canais"}` : "Memória", "lbl bus", "middle");
    // CPU -> placa de vídeo (PCIe)
    if (dgpu || !d.laptop) {
      tr += bus([[cx - 2, cb], [cx - 2, slotY]], 4, 7, 0, dgpu ? gpuC : "off");
      g += t(cx - 22, (cb + slotY) / 2 + 4, d.laptop ? "PCIe" : "PCIe x16", "lbl bus", "end");
    }
    // CPU -> chipset (dois fios), chipset -> BIOS (SPI)
    tr += bus([[cr - 20, cb], [cr - 20, chy - 6], [chip.x, chy - 6]], 2, 7, 12, "");
    const spiX = Math.max(chip.x + 50, ramR + 14), spiY = bios.y + bios.h / 2;
    tr += bus([[spiX, chip.y], [spiX, spiY], [bios.x, spiY]], 2, 6, 12, biosC);
    g += t((spiX + bios.x) / 2, spiY - 10, "SPI", "lbl bus", "middle");
    // chipset -> discos (M.2 e SATA), em leque: cada trilha dobra num ponto próprio para não cruzar
    const devs = [...nvme.map((k) => ({ k, m2: true })), ...sata.map((k) => ({ k, m2: false }))], n = devs.length;
    devs.forEach((v, i) => {
      v.y = Math.max(140, Math.min(340, chy + (i - (n - 1) / 2) * 34));
      v.yo = chy + (i - (n - 1) / 2) * 7;
      v.c = v.k.system && pend.has("disk") ? "care" : "";
    });
    const up = devs.filter((v) => v.y < v.yo - 0.5), down = devs.filter((v) => v.y > v.yo + 0.5).reverse();
    [up, down].forEach((list) => list.forEach((v, r) => (v.bx = chip.x + chip.w + 12 + r * 7)));
    devs.forEach((v) => {
      const a = [chip.x + chip.w, v.yo], b = [devX, v.y];
      tr += bus(v.bx ? [a, [v.bx, v.yo], [v.bx, v.y], b] : [a, [devX, v.yo]], 1, 0, 8, v.c);
    });

    // peças (por cima das trilhas, com fundo opaco)
    g += `<rect class="pcb" x="1" y="1" width="718" height="358" rx="14"/>`;
    g += `<g>${tip(d.cpu.name || "Processador")}<rect class="part on" x="${cpu.x}" y="${cpu.y}" width="${cpu.s}" height="${cpu.s}" rx="8"/>`
      + `<rect class="die" x="${cx - 33}" y="${cy - 33}" width="66" height="66" rx="4"/><circle class="pin" cx="${cpu.x + 11}" cy="${cpu.y + 11}" r="2.5"/>`
      + t(cx, cy + 5, "CPU", "lbl b", "middle") + `</g>`
      + t(cx, cpu.y - 16, d.cpu.cores ? `${d.cpu.cores} núcleos · ${d.cpu.threads} threads` : "Processador", "lbl", "middle");
    for (let i = 0; i < slots; i++) {
      const m = mods[i], x = x0 + i * (sw + gap);
      g += `<g>${tip(m ? [m.slot, gb(m.size), m.type, m.configured ? m.configured + " MT/s" : ""].filter(Boolean).join(" · ") : "Slot livre")}`
        + `<rect class="part ${m ? "on " + ramC : ""}" x="${x}" y="${ramY}" width="${sw}" height="${ramH}" rx="3"/>`
        + (m ? `<text class="lbl sm" transform="translate(${x + sw / 2 + 4} ${ramY + ramH - 8}) rotate(-90)">${esc(gb(m.size))}</text>` : "") + `</g>`;
    }
    g += t((x0 + ramR) / 2, ramY + ramH + 20, `${mods.length} de ${slots} slots`, "lbl", "middle");
    // vídeo: slot PCIe x16 no PC de mesa, chip soldado no notebook
    if (!d.laptop) {
      g += `<g>${tip(dgpu ? dgpu.name : "Slot PCIe x16 livre")}<rect class="part ${dgpu ? "on " + gpuC : ""}" x="${cpu.x}" y="${slotY}" width="330" height="20" rx="4"/></g>`
        + t(cpu.x, slotY + 44, dgpu ? dgpu.name : "Slot PCIe x16 livre", "lbl b")
        + (dgpu && dgpu.vram ? t(cpu.x, slotY + 62, `${gb(dgpu.vram)} de vídeo`, "lbl") : gpu ? t(cpu.x, slotY + 62, `Vídeo integrado: ${gpu.name}`, "lbl") : "");
    } else if (dgpu) {
      const gx = cx - 2 - 30;
      g += `<g>${tip(dgpu.name)}<rect class="part on ${gpuC}" x="${gx}" y="${slotY}" width="60" height="56" rx="6"/>`
        + `<rect class="die" x="${gx + 15}" y="${slotY + 13}" width="30" height="30" rx="3"/>` + t(gx + 30, slotY + 32, "GPU", "lbl sm b", "middle") + `</g>`
        + t(gx + 76, slotY + 24, dgpu.name, "lbl b") + (dgpu.vram ? t(gx + 76, slotY + 42, `${gb(dgpu.vram)} de vídeo`, "lbl") : "");
    } else if (gpu) g += t(cpu.x, slotY + 24, `Vídeo integrado no processador: ${gpu.name}`, "lbl");
    // chipset e BIOS
    g += `<g>${tip("Chipset: liga a CPU aos discos SATA, às portas USB e à BIOS")}<rect class="part on" x="${chip.x}" y="${chip.y}" width="${chip.w}" height="${chip.h}" rx="6"/>`
      + `<circle class="pin" cx="${chip.x + 9}" cy="${chip.y + 9}" r="2"/>` + t(chip.x + chip.w / 2, chy + 4, "Chipset", "lbl sm b", "middle") + `</g>`;
    g += `<g>${tip(["BIOS", d.bios.vendor, d.bios.version].filter(Boolean).join(" · "))}<rect class="part on ${biosC}" x="${bios.x}" y="${bios.y}" width="${bios.w}" height="${bios.h}" rx="5"/>`
      + t(bios.x + bios.w / 2, bios.y + 26, "BIOS", "lbl b", "middle") + `</g>` + t(bios.x + bios.w / 2, bios.y + bios.h + 18, d.bios.mode || "", "lbl sm", "middle");
    // discos: pente M.2 ou conector SATA, com o tamanho ao lado
    devs.forEach((v) => {
      const k = v.k, y = v.y, name = [k.name, k.bus, gb(k.size)].filter(Boolean).join(" · ");
      if (v.m2) g += `<g>${tip(name)}<path class="part on ${v.c}" d="M${devX} ${y - 6}h46l3 3v6l-3 3h-46Z"/><circle class="pin" cx="${devX + 49 - 5}" cy="${y}" r="1.8"/>`
        + `<path class="tick" d="M${devX + 6} ${y - 6}v12"/></g>` + t(devX + 60, y + 4, `M.2 · ${gb(k.size)}`, "lbl sm");
      else g += `<g>${tip(name)}<path class="part on ${v.c}" d="M${devX} ${y - 7}h22v14h-22v-4h4v-6h-4Z"/></g>`
        + t(devX + 30, y + 4, `${k.media || k.bus || "Disco"} · ${gb(k.size)}`, "lbl sm");
    });
    return `<svg viewBox="0 0 720 360" role="img" aria-label="Desenho da placa com o que foi encontrado e como as peças se ligam">${tr}${g}</svg>`;
  }

  // ---- aba Leituras
  const PILL = { ok: '<span class="pill ok">OK</span>', adjust: '<span class="pill care">Ajustar</span>', unknown: '<span class="pill na">Sem leitura</span>', info: "" };
  function paintRead() {
    const box = $("#hwbox");
    if (!box) return;
    const re = $("#hwre");
    if (re) { re.disabled = S.loading; re.textContent = S.loading ? "Lendo…" : "Ler de novo"; }
    refreshing(box, S.again);
    if (!S.data) {
      if (S.loading) W.put(box);
      else box.innerHTML = '<div class="panel tw-empty">Não consegui ler o hardware.</div>';
      return;
    }
    const d = S.data, cs = checks(), graded = cs.filter((c) => c.status === "ok" || c.status === "adjust");
    const ok = graded.filter((c) => c.status === "ok").length, pend = cs.filter((c) => c.status === "adjust"), bar = cs.filter((c) => c.status !== "info");
    const sys = (d.disks || []).find((x) => x.system), gpu = mainGpu(d);
    const spec = (k, v) => `<div class="hw-spec"><span>${k}</span><b>${esc(v || "Sem leitura")}</b></div>`;
    const groups = [...new Set(cs.map((c) => c.group))];
    box.innerHTML = `
      <div class="hw-top">
        <section class="panel hw-board">
          <div class="hw-head"><div class="muted">${d.laptop ? "Notebook" : "Placa-mãe"}</div><b>${esc(boardName(d) || "Sem leitura")}</b></div>
          <div class="hw-specs">${spec("Processador", d.cpu.name)}${spec("Vídeo", gpu && gpu.name)}${spec("Armazenamento", sys && `${sys.name} (${gb(sys.size)})`)}
            ${spec("BIOS", [d.bios.vendor, d.bios.version, dt(d.bios.date)].filter(Boolean).join(" · "))}</div>
          <div class="hw-draw">${board()}</div>
        </section>
        <section class="panel hw-score">
          <div class="muted">Conferências de BIOS e hardware</div>
          <div class="sc-n"><strong>${ok}</strong><span>de ${graded.length} em ordem</span></div>
          ${pend.length ? `<span class="pill care">${pend.length} ${pend.length === 1 ? "ajuste pendente" : "ajustes pendentes"}</span>` : '<span class="pill ok">Nada pendente</span>'}
          <div class="hw-segs">${bar.map((c) => `<i class="${c.status}" title="${esc(c.title)}"></i>`).join("")}</div>
          <div class="hw-legend"><span><i class="ok"></i>Em ordem</span><span><i class="adjust"></i>Ajustar</span><span><i class="unknown"></i>Sem leitura</span></div>
          <div class="hw-pend">${pend.slice(0, 3).map((c) => `<div class="hw-pitem"><b>${esc(c.title)}</b><div class="muted">${esc(c.desc)}</div>
            <button class="ghost sm" data-steps="${c.key}">Ver passo a passo</button></div>`).join("") || '<div class="muted">Nenhum ajuste de BIOS ou hardware pendente para jogos.</div>'}
            ${pend.length > 3 ? `<div class="muted">E mais ${pend.length - 3} na lista abaixo.</div>` : ""}</div>
        </section>
      </div>
      <div class="tw-wrap">${groups.map((g) => `<section class="tw-grp"><div class="tw-lab"><b>${esc(g)}</b>${(() => {
        const gg = cs.filter((c) => c.group === g), a = gg.filter((c) => c.status === "adjust").length;
        return a ? `<div class="sum">${a} para ajustar</div>` : "";
      })()}</div><div class="panel tw-list">${cs.filter((c) => c.group === g).map((c) => `<div class="tw-row hw-row">
        <div><div class="nm">${esc(c.title)}</div>${c.desc ? `<div class="ds">${esc(c.desc)}</div>` : ""}</div>
        <div class="hw-val"><span>${esc(c.value)}</span>${PILL[c.status]}</div></div>`).join("")}</div></section>`).join("")}</div>`;
  }

  // ---- aba Passo a passo
  const STEPS = {
    xmp: { t: "Ligar o XMP / EXPO (memória na velocidade certa)", where: {
      asus: "Ai Tweaker > Ai Overclock Tuner: XMP I (no EZ Mode é o botão X.M.P. ou D.O.C.P.)", msi: "Botão A-XMP ou XMP no topo da tela inicial (EZ Mode)",
      gigabyte: "Tweaker > Extreme Memory Profile (X.M.P.): Profile1 (AMD: EXPO)", asrock: "OC Tweaker > DRAM Configuration > Load XMP Setting: XMP 2.0 Profile 1" },
      any: "Procure XMP, EXPO, DOCP ou A-XMP no menu de memória (DRAM) e escolha o perfil 1.",
      after: "Se o PC não ligar ou reiniciar sozinho depois, a placa volta ao padrão em algumas tentativas. Se não voltar, limpe a CMOS pelo manual." },
    cores: { t: "Ligar todos os núcleos", where: {}, any: "Na BIOS, procure Active Processor Cores (ou Downcore) e escolha All ou Auto.", after: "" },
    limit: { t: "Tirar o limite do processador", where: {}, any: "Quase nunca é na BIOS: limpe o cooler e as entradas de ar, veja a temperatura em Saúde e, no notebook, use a fonte original ligada na tomada.",
      after: "Depois abra esta tela de novo. O histórico olha os últimos 7 dias, então o aviso antigo demora a sumir." },
    dual: { t: "Usar dois pentes de memória", where: {}, any: "Não é na BIOS: com o PC desligado da tomada, coloque um segundo pente igual ao atual.",
      after: "Com dois pentes, use os slots que o manual indica (quase sempre A2 e B2: o 2º e o 4º contando a partir da CPU)." },
    rebar: { t: "Ligar o Resizable BAR", where: {
      asus: "Advanced > PCI Subsystem Settings: Above 4G Decoding Enabled e Re-Size BAR Support Auto", msi: "Settings > Advanced > PCI Subsystem Settings: Above 4G memory Enabled e Re-Size BAR Support Enabled",
      gigabyte: "Settings > IO Ports: Above 4G Decoding Enabled e Re-Size BAR Support Auto", asrock: "Advanced > Chipset Configuration: Above 4G Decoding Enabled e C.A.M. (Clever Access Memory) Enabled" },
      any: "Procure Above 4G Decoding e Re-Size BAR (ou Smart Access Memory) e deixe os dois ligados.",
      after: "Precisa do modo UEFI (CSM desligado). Depois confira no painel da NVIDIA ou no AMD Software se aparece como ligado." },
    secure: { t: "Ligar o Secure Boot", where: {
      asus: "Boot > Secure Boot > OS Type: Windows UEFI mode", msi: "Settings > Security > Secure Boot: Enabled", gigabyte: "Boot > Secure Boot: Enabled",
      asrock: "Security > Secure Boot: Enabled" },
      any: "Procure Secure Boot (normalmente em Boot ou Security) e deixe Enabled.",
      after: "Precisa do modo UEFI (CSM desligado). Se pedir chaves, escolha Install default Secure Boot keys ou Restore Factory Keys." },
    tpm: { t: "Ligar o TPM", where: { asus: "Advanced > AMD fTPM configuration ou PCH-FW Configuration > PTT: Enabled", msi: "Settings > Security > Trusted Computing: Security Device Support Enabled",
      gigabyte: "Settings > Miscellaneous: AMD CPU fTPM ou Intel Platform Trust Technology (PTT): Enabled", asrock: "Security: AMD fTPM switch ou Intel PTT: Enabled" },
      any: "Procure fTPM (AMD) ou PTT (Intel), às vezes dentro de Security ou Trusted Computing, e deixe Enabled.", after: "" },
    mode: { t: "Sair do modo Legacy para UEFI", risk: true, where: {},
      any: "Cuidado: se desligar o CSM antes de converter o disco, o Windows não liga. Primeiro converta o disco: abra o Prompt como administrador e rode mbr2gpt /validate /allowFullOS e depois mbr2gpt /convert /allowFullOS. Só então desligue o CSM (Boot > CSM: Disabled).",
      after: "Faça um backup antes. Se não tiver certeza, peça ajuda a quem entende: é o único passo desta lista com risco de o PC não ligar." },
    driver: { t: "Atualizar o driver de vídeo", where: {}, any: "Não é na BIOS: abra o NVIDIA App, o AMD Software ou o Intel Graphics Software e atualize. Ou baixe no site do fabricante da placa de vídeo.", after: "" },
    disk: { t: "Passar o Windows para um SSD", where: {}, any: "Troca de peça: instale um SSD e clone o Windows para ele (Macrium Reflect ou a ferramenta do fabricante do SSD), ou instale o Windows do zero nele.", after: "" },
  };
  function paintSteps() {
    const box = $("#hwsteps");
    if (!box) return;
    if (!S.data) { if (S.loading) W.put(box); else box.innerHTML = '<div class="panel tw-empty">Abra a aba Leituras primeiro.</div>'; return; }
    const mk = maker(), pend = checks().filter((c) => c.status === "adjust"), canReboot = S.data.bios.mode === "UEFI";
    const card = (key) => {
      const s = STEPS[key];
      if (!s) return "";
      const where = s.where[mk];
      return `<div class="tw-row hw-step ${S.focus === key ? "focus" : ""}" id="st-${key}"><div>
        <div class="nm">${esc(s.t)}${s.risk ? ' <span class="rk high">Risco alto</span>' : ""}</div>
        ${where ? `<div class="ds"><b>${NAME[mk]}:</b> ${esc(where)}</div><div class="ds">Em outras placas: ${esc(s.any.charAt(0).toLowerCase() + s.any.slice(1))}</div>` : `<div class="ds">${esc(s.any)}</div>`}
        ${s.after ? `<div class="ds">${esc(s.after)}</div>` : ""}</div></div>`;
    };
    box.innerHTML = `<div class="tw-wrap">
      <section class="tw-grp"><div class="tw-lab"><b>Entrar na BIOS</b><div class="sum">${mk ? `Placa ${NAME[mk]}: tecla ${KEY[mk]}.` : "A tecla costuma ser Del, F2 ou F10."}</div></div>
        <div class="panel tw-list"><div class="tw-row"><div>
          <div class="nm">Como abrir</div>
          <div class="ds">1. Salve o que estiver aberto e reinicie o PC.</div>
          <div class="ds">2. Assim que a tela apagar, aperte ${mk ? KEY[mk] : "Del (ou F2)"} várias vezes até aparecer a BIOS.</div>
          <div class="ds">3. Se abrir no modo simples (EZ Mode), aperte F7 para o modo avançado.</div>
          <div class="ds">4. Ao terminar, aperte F10 para salvar e sair. Para desistir, saia sem salvar (Esc, Discard changes).</div>
        </div>${canReboot ? '<button class="ghost sm" id="hwboot">Reiniciar e abrir a BIOS</button>' : ""}</div></div></section>
      <section class="tw-grp"><div class="tw-lab"><b>O que ajustar</b><div class="sum">${pend.length ? `${pend.length} ${pend.length === 1 ? "item pendente" : "itens pendentes"} neste PC.` : "Nada pendente neste PC."}</div></div>
        <div class="panel tw-list">${pend.length ? pend.map((c) => card(c.key)).join("") : '<div class="tw-empty">Tudo o que dá para conferir está em ordem.</div>'}</div></section>
      <section class="tw-grp"><div class="tw-lab"><b>Outros ajustes</b><div class="sum">Já em ordem ou sem leitura. Ficam aqui para consulta.</div></div>
        <div class="panel tw-list">${Object.keys(STEPS).filter((k) => !pend.some((c) => c.key === k) && !(S.data.laptop && (k === "xmp" || k === "rebar"))).map(card).join("")}</div></section>
    </div>`;
    const b = $("#hwboot");
    if (b) b.onclick = async () => {
      if (needAdmin()) return;
      if (!await confirmBox({ title: "Reiniciar e abrir a BIOS?", ok: "Reiniciar agora", danger: true,
        body: "O PC reinicia em 5 segundos e abre direto a tela da BIOS (UEFI). Salve e feche o que estiver aberto antes.\n\nO WebDark não muda nada na BIOS: você faz os ajustes lá, seguindo esta tela." })) return;
      toast((await api.bios_reboot()) ? "Reiniciando em 5 segundos…" : "Não consegui pedir para abrir a BIOS. Use a tecla na hora em que o PC ligar.");
    };
    if (S.focus) { const el = $("#st-" + S.focus); if (el) el.scrollIntoView({ block: "center" }); S.focus = null; }
  }

  on("hw:state", (d) => {
    const first = !S.data;
    S.data = d; S.loading = false; S.again = false; W.stop(); paintRead(); paintSteps();
    if (first) { revealList($("#hwbox")); revealList($("#hwsteps")); }
  });
  // antes a tela mostrava "Não consegui ler o hardware" enquanto a primeira leitura ainda estava acontecendo
  function load() { if (S.loading || S.again) return; S.loading = !S.data; if (S.loading) { W.start(); paintRead(); paintSteps(); } api.hw_scan(); }

  async function save() {
    if (!S.data) return;
    const r = await api.hw_save_report(checks().map(({ group, title, value, status, desc }) => ({ group, title, value, status, desc })));
    if (r && r.ok) toast("Relatório salvo em " + r.path);
    else if (r && r.msg) toast("Não consegui salvar: " + r.msg);
  }

  const read = {
    mount(el) {
      el.innerHTML = `<div class="scrhead"><div><div class="muted" style="margin-top:0">O que dá para ler da placa, da BIOS e das peças, e o que vale ajustar para jogos. Esta tela só lê: nada é mudado.</div></div>
          <div class="tools"><button class="ghost sm" id="hwre">Ler de novo</button><button class="ghost sm" id="hwsave">Salvar relatório</button></div></div>
        <div class="scroll"><div class="hw" id="hwbox"></div></div>`;
      // ler de novo: a leitura atual fica na tela (apagada) até a nova chegar; fresh = sem mandar a guardada antes
      $("#hwre").onclick = () => { if (S.loading || S.again) return; S.again = true; S.loading = true; paintRead(); api.hw_scan(true); };
      $("#hwsave").onclick = save;
      $("#hwbox").onclick = (e) => { const b = e.target.closest("[data-steps]"); if (b) { S.focus = b.dataset.steps; go("bios", "biosguide"); } };
      paintRead();
    },
    show() { load(); },
  };
  const steps = {
    mount(el) {
      el.innerHTML = `<div class="muted tabsub">Onde fica cada opção na BIOS, pelo fabricante da sua placa. O WebDark não mexe na BIOS: você faz o ajuste lá.</div>
        <div class="scroll"><div id="hwsteps"></div></div>`;
      paintSteps();
    },
    show() { load(); },
  };
  // ---- aba Limitações: o que está segurando o PC (limitacoes.py)
  const L = { rows: null, test: [], running: false };
  const limRow = (r) => `<div class="tw-row"><div><div class="nm">${esc(r.title)}</div>${r.desc ? `<div class="ds">${esc(r.desc)}</div>` : ""}</div>
    <div class="hw-val"><span>${esc(r.value)}</span>${PILL[r.status]}</div></div>`;
  function paintLimits() {
    const box = $("#limbox");
    if (!box) return;
    const btn = $("#limtest");
    btn.textContent = L.running ? "Parar o teste" : "Testar com carga (30 s)";
    if (!L.rows) { box.innerHTML = '<div class="panel tw-empty">Lendo os limites…</div>'; return; }
    const all = [...L.test, ...L.rows], bad = all.filter((r) => r.status === "adjust");
    const head = bad.length ? `Há ${bad.length} ${bad.length === 1 ? "coisa segurando" : "coisas segurando"} o PC`
      : L.test.length ? "Nada está limitando o PC" : "Nada limitando com o PC parado";
    const grp = (name, sum, rows) => `<section class="tw-grp"><div class="tw-lab"><b>${name}</b><div class="sum">${sum}</div></div><div class="panel tw-list">${rows}</div></section>`;
    const loading = '<div class="tw-row"><div><div class="nm">Testando…</div><div class="ds">Primeiro o processador (15 s), depois a placa de vídeo numa janela à parte. A ventoinha pode subir.</div></div></div>';
    const names = [...new Set(L.rows.map((r) => r.group))];
    box.innerHTML = `<b>${head}</b>`
      + (L.running || L.test.length ? grp("Com carga", "", L.running ? loading : L.test.map(limRow).join(""))
        : '<div class="muted">Calor e energia só aparecem com carga: faça o teste.</div>')
      + names.map((n) => grp(n, "", L.rows.filter((r) => r.group === n).map(limRow).join(""))).join("");
  }
  async function limTest() {
    if (L.running) { api.limits_cancel(); return; }
    L.running = true; paintLimits();
    const r = await api.limits_test();
    if (r && r.msg) { L.running = false; paintLimits(); toast(r.msg); }
  }
  on("lim:state", (d) => { L.rows = d.rows; L.running = d.running; paintLimits(); });
  on("lim:test", (d) => { L.running = false; L.test = d.rows || []; paintLimits(); });
  const limits = {
    mount(el) {
      el.innerHTML = `<div class="scrhead"><div><div class="muted" style="margin-top:0">O que está segurando o processador, a placa de vídeo, a memória e o disco. Só lê: nada é mudado.</div></div>
          <div class="tools"><button class="ghost sm" id="limre">Ler de novo</button><button class="ghost sm" id="limtest"></button></div></div>
        <div class="scroll"><div class="tw-wrap" id="limbox"></div></div>`;
      $("#limre").onclick = () => api.limits_read();
      $("#limtest").onclick = limTest;
      paintLimits();
    },
    show() { api.limits_read(); },
  };
  return { read, steps, limits, checks, state: S };
})();

Pages.bios = makeGroup("Hardware e BIOS", "A placa, a BIOS e as peças do seu PC, com o que vale ajustar para jogos.", [
  ["hw", "Leituras", HW.read],
  ["limits", "Limitações", HW.limits],
  ["biosguide", "Passo a passo", HW.steps],
]);
