// Central de ajuda: explica cada tela e cada botão, sem travar nada. Tem o botão flutuante (dicas da tela atual,
// com "mostrar onde fica" que acende o botão) e a tela "Ajuda" com um plano de otimização no seu ritmo.

// ---- dicas por tela (a chave é a aba aberta; sel = o botão que acende)
// dicas comuns das telas de ajustes (pagestweaks.js)
const TW_TIPS = [
  ["Aplicar e desfazer", "Cada ajuste tem um botão. Aplicado quer dizer que já está valendo; com o mouse em cima ele vira Desfazer e volta ao padrão do Windows.", "#twk"],
  ["Etiquetas", "Risco médio e Risco alto avisam que algo pode dar errado. Reiniciar quer dizer que só vale depois de reiniciar o PC.", "#twk"],
  ["Antes de ligar", "Abra “O que muda e o que pode dar errado” para ler o detalhe. O primeiro ajuste de sistema cria um ponto de restauração.", "#twk"]];
const TIPS = {
  fpsadj: ["Ajustes de FPS", "Ajustes do Windows para jogos e placa de vídeo.", TW_TIPS],
  input: ["Input Lag", "Mouse, teclado e relógio do Windows.", TW_TIPS],
  sysadj: ["Ajustes do sistema", "CPU, interface e energia.", TW_TIPS],
  memadj: ["Ajustes de memória", "Como o Windows usa a RAM.", TW_TIPS],
  netadj: ["Ajustes de rede", "Registro e placa de rede.", TW_TIPS],
  storage: ["Armazenamento", "SSD, NTFS e o disco do sistema.", TW_TIPS.concat([["Otimizar o disco (TRIM)", "Em SSD, avisa o disco o que sobrou livre. Mantém a velocidade com o tempo.", "#opt"]])],
  privacy: ["Privacidade", "Telemetria, serviços e Explorador de Arquivos.", TW_TIPS],
  home: ["Início", "O que fazer agora para o PC ficar melhor, do mais importante para o menos.", [
    ["A fila", "Cada passo tem um botão. Ele mostra o que vai fazer e o que você ganha, e só age depois do seu sim.", "#hm-queue"],
    ["Agora não", "Esconde o passo por 7 dias.", "#hm-queue"],
    ["Os cartões", "Temperatura, disco, travadas e tempo para ligar. Clique num para abrir a tela dele.", "#hm-cards"]]],
  live: ["Ao vivo", "Como o PC está agora e o que tem dentro dele.", [
    ["Ao vivo", "Processador, memória, disco do sistema e ping, atualizados a cada poucos segundos.", ".live4"],
    ["Ficha técnica", "Modelo, processador, placa de vídeo, memória e discos do seu PC.", "#specs"]]],
  hw: ["Hardware e BIOS", "O que dá para ler da placa, da BIOS e das peças. Esta tela só lê: nada é mudado.", [
    ["Nota", "Quantas conferências estão em ordem. Os itens para ajustar aparecem logo abaixo, com o passo a passo.", ".hw-score"],
    ["Desenho da placa", "Feito com o que foi lido: núcleos, pentes de memória, placa de vídeo e discos.", ".hw-draw"],
    ["Salvar relatório", "Grava tudo num arquivo de texto, bom para mandar para quem vai te ajudar.", "#hwsave"]]],
  biosguide: ["Passo a passo da BIOS", "Onde fica cada opção, pelo fabricante da sua placa.", [
    ["Entrar na BIOS", "A tecla certa para a sua placa. Com administrador, dá para reiniciar direto na BIOS.", "#hwboot"]]],
  clean: ["Limpeza", "Escolha o que limpar. Nada aqui apaga documentos, fotos ou senhas.", [
    ["Analisar de novo", "Mede de novo quanto cada item ocupa.", "#clre"],
    ["Limpar marcados", "Limpa os itens marcados. Feche os navegadores antes pra liberar mais.", "#clrun"],
    ["Desligar hibernação", "Apaga o arquivo hiberfil.sys (vários GB). Você perde o “Iniciar Rápido” e a hibernação; suspender e desligar continuam normais.", "#hib"],
    ["DISM (componentes antigos)", "Remove restos de atualizações antigas do Windows. Demora uns minutos e fica parado em 20% ou 40%: é normal.", "#dism"],
    ["Limpeza de Disco do Windows", "Abre a ferramenta do próprio Windows, que apaga o Windows.old e instalações antigas.", "#cmgr"]]],
  dirs: ["Pastas", "Mostra quais pastas ocupam mais espaço, em ordem.", [
    ["Escanear", "Mede o disco escolhido. O disco inteiro pode levar 1 ou 2 minutos.", "#dscan"],
    ["Subir uma pasta", "Volta uma pasta acima. Clique no nome de uma pasta pra entrar nela.", "#dup"]]],
  files: ["Arquivos grandes", "Acha os arquivos que mais pesam e avisa o risco de apagar cada um.", [
    ["Procurar", "Varre o disco atrás de arquivos maiores que o tamanho escolhido. Continua em segundo plano se você sair da tela.", "#scan"],
    ["Risco: Seguro, Cuidado, Perigo", "SEGURO: o programa recria sozinho. CUIDADO: só você sabe se precisa. NÃO APAGUE: pode quebrar o Windows (fica trancado).", ".legend"],
    ["Apagar todos os seguros", "Manda pra lixeira só o que está marcado como seguro. Dá pra recuperar da lixeira do Windows.", "#delsafe"]]],
  dups: ["Duplicados", "Acha arquivos idênticos espalhados e deixa uma cópia de cada.", [
    ["Procurar", "Compara o conteúdo dos arquivos, não só o nome. Pode levar alguns minutos.", "#dupgo"],
    ["Mandar marcados pra lixeira", "Em cada grupo, uma cópia sempre fica sem marca. O app nunca deixa apagar todas as cópias.", "#dupdel"]]],
  dl: ["Downloads antigos", "Lista o que está parado na pasta Downloads há muito tempo.", [
    ["Listar", "Só lista. Nada é apagado sozinho.", "#dlgo"],
    ["Marcar os seguros", "Marca de uma vez os instaladores e arquivos que o app considera seguros.", "#dlsafe"],
    ["Mandar marcados pra lixeira", "Manda os marcados pra lixeira, com confirmação.", "#dldel"]]],
  bloat: ["Bloatware", "Apps que vêm com o Windows e quase ninguém usa. Dá pra reinstalar pela Microsoft Store.", [
    ["Marcar recomendados", "Marca o que é lixo de verdade: jogos de fábrica, propaganda, apps de teste.", "#rec"],
    ["Remover marcados", "Remove os apps marcados. Se for administrador, cria um ponto de restauração antes.", "#rm"]]],
  progs: ["Programas instalados", "Os programas do seu PC, dos maiores pros menores. Os suspeitos vêm primeiro.", [
    ["Marcar suspeitos", "Marca antivírus de teste, barras de ferramentas e “otimizadores” duvidosos.", "#marksus"],
    ["Desinstalar marcados", "Desinstala vários de uma vez. Você escolhe: automático, um de cada vez ou todos juntos. Cada desinstalador pede sua confirmação.", "#unmany"],
    ["Fila de desinstalação", "Quando o desinstalador não aceita dois ao mesmo tempo, o próximo só abre quando o anterior termina. Dá pra pular ou parar.", "#uq"]]],
  power: ["Energia e clock", "Plano de energia e clock da CPU.", [
    ["Plano de energia", "Em PC de mesa, “Alto desempenho” deixa tudo mais ágil e não gasta bateria. Em notebook gasta mais bateria.", "#plans"],
    ["Tela e suspensão", "Define depois de quanto tempo parado a tela desliga e o PC dorme.", "#tapply"],
    ["Clock da CPU", "Limita o clock máximo para a CPU esquentar menos. Abaixo de 100% desliga o turbo.", "#clk"]]],
  start: ["Inicialização", "Tudo que liga junto com o Windows, inclusive o que o Gerenciador de Tarefas esconde.", [
    ["Desligar os recomendados", "Desliga o que quase ninguém precisa abrindo sozinho. O Windows liga mais rápido. Dá pra religar depois.", "#rec"],
    ["Detalhes", "Clique num item da lista pra ler o que ele é e se vale desligar.", "#detail"]]],
  net: ["Rede", "Internet mais rápida e estável.", [
    ["Wi-Fi e adaptadores", "Mostra a velocidade de cada placa de rede e o sinal do Wi-Fi.", "#n-wifi"],
    ["Melhor DNS", "Testa vários servidores de DNS de verdade e mostra qual responde mais rápido. Ajuda os sites a começarem a abrir, não muda o ping dos jogos. Trocar não é obrigatório e dá pra voltar ao automático.", "#n-dnstest"],
    ["Otimização de Entrega", "Impede o Windows de usar sua internet pra repassar atualizações a outros PCs.", "#n-do"],
    ["Limitar programas", "Limita o que um programa envia. Pode causar instabilidade: use com cuidado.", "#n-lim"],
    ["Drivers de rede", "Mostra a idade do driver do Wi-Fi e do cabo e leva você ao Windows Update pra baixar drivers.", "#n-drv"],
    ["Reparar a rede", "Os comandos clássicos de reparo (ipconfig e netsh). Os mais fortes pedem reiniciar o PC.", "#n-fix"]]],
  gamemode: ["Modo game", "Mais RAM para o jogo sem fechar nada e sem cortar a chamada nem a música.", [
    ["Ligar sozinho", "Com isto ligado, quando um jogo abre, os apps fora da tela ficam só com o que você usa e o resto sai da RAM. Desligar devolve tudo na hora.", "#gmsw"],
    ["Ver o que aconteceria", "Simula agora, sem mudar nada: mostra o que cada app pausaria, aliviaria ou manteria e quanto liberaria.", "#gmprev"],
    ["Regra de cada app", "Automático mantém a chamada e a música. Não mexer deixa o app como está. Congelar tudo para o app inteiro durante o jogo.", "#gmrows"],
    ["O que aconteceu", "O registro do que o Modo game fez e desfez.", "#gmlog"]]],
  mem: ["Memória", "Veja como a RAM está dividida, quem pesa nela e quando ela apertou.", [
    ["Memória agora", "Em uso, comprimida, cache e livre. O cache volta na hora quando um programa precisa, então não é RAM perdida.", "#m-ram"],
    ["Liberar memória", "Faz o que o RAMMap faz. Vale quando um jogo engasga com a RAM livre perto de zero; com o PC parado não muda nada.", "#m-free"],
    ["Quem mais usa", "Os programas que mais ocupam a RAM agora, somando todos os processos de cada um.", "#m-top"],
    ["Quando a RAM apertou", "O WebDark anota quando a RAM aperta, com o jogo e quem mais usava, e avisa programas que só crescem (vazamento).", "#m-hist"],
    ["Modo game", "Congelar e aliviar os apps que ficam abertos enquanto você joga agora fica no Modo game.", "#m-apps"],
    ["Arquivo de paginação", "Mostra se está no automático (o melhor). Se estiver fixo, dá pra voltar ao automático.", "#m-pf"],
    ["Compressão de memória", "Mostra se a compressão está ligada (padrão do Windows) e religa se algum otimizador desligou.", "#m-mma"]]],
  game: ["Verificação de jogos", "O que costuma estar errado e tira FPS sem você saber.", [
    ["Placa de vídeo certa", "Em notebook com duas placas, marca os jogos pra usar a dedicada. Dá pra desfazer.", "#g-list"],
    ["Monitor e driver", "Avisa se a tela está abaixo da taxa máxima ou se o driver de vídeo está velho.", "#g-list"],
    ["Verificar de novo", "Roda a verificação outra vez depois de mudar algo.", "#g-again"]]],
  health: ["Saúde", "Veja se o disco está bom e conserte problemas do Windows.", [
    ["Saúde do disco", "Mostra se o disco avisa que vai falhar. Se aparecer alerta, faça backup antes de qualquer coisa.", "#hd"],
    ["Diagnóstico geral", "Confere sinais de problema no Windows.", "#rd"],
    ["Atualizações e drivers", "Só avisa o que está pendente. Não instala nada sozinho.", "#updbtn"]]],
  security: ["Temperatura", "Vigia o calor do PC e baixa o clock sozinho se esquentar demais. Tudo começa desligado.", [
    ["Interruptor do vigia", "Liga ou desliga o vigia. Desligado, o app não mexe em nada.", "#sw-on"],
    ["Curva de temperatura", "Arraste os pontos: em cada temperatura, quanto do clock o PC pode usar.", "#curve"],
    ["Sugerir pra mim", "Monta uma curva sob medida pro seu processador.", "#sug"]]],
  bench: ["Benchmark", "Mede cada ajuste sem risco ligado e desligado neste PC.", [
    ["Começar", "Testa um por um e volta ao que era. Só muda de vez o que você mandar.", "#bn-start"]]],
  travadas: ["Travadas", "O que o PC fazia quando engasgou, congelou ou desligou.", [
    ["Vigiar o PC", "Anota os momentos ruins, no jogo e fora dele, com o WebDark aberto. A causa mostrada é a mais provável.", "#tv-on"]]],
  proc: ["Processos", "Quem está pesando agora.", [
    ["Atualizar sozinho", "Mantém a lista viva. Desligue se quiser olhar com calma.", "#auto"],
    ["Fechar um programa", "Você perde o que não foi salvo nele. Os do Windows ficam trancados.", "#list"]]],
  settings: ["Configurações", "Atualizações, ponto de restauração, aparência e modo segundo plano.", [
    ["Procurar atualização", "Confere agora se tem versão nova do WebDark.", "#updcheck"],
    ["Ponto de restauração", "Tira uma “foto” do Windows pra você voltar atrás se um ajuste der problema. Precisa de administrador.", "#restore"],
    ["Modo segundo plano", "Fecha na bandeja e confere o PC de tempos em tempos com prioridade mínima.", "#s-bg"]]],
  dock: ["Dock (beta)", "Dock e barra do topo no estilo do macOS, com animações fluidas.", [
    ["Instalar e ligar", "Copia o dock que veio no WebDark para a sua pasta de usuário e abre. Ele fica no lugar da barra de tarefas do Windows.", "#dk-body"],
    ["Desligar", "Fecha o dock e a barra de tarefas do Windows volta na hora. Também dá para clicar com o botão direito no dock e escolher Sair.", "#dk-body"],
    ["Ajustes", "Cada mudança fecha o dock e abre de novo por um instante, porque ele só lê as opções quando abre.", "#dk-body"]]],
};

// ---- plano de otimização (a ordem sugerida pra quem não sabe por onde começar)
const PLAN = [
  { k: "quick", icon: "", t: "Faça a limpeza", where: ["space", "clean"], sel: "#clrun", level: "Seguro", time: "1 min",
    d: "Limpa temporários, lixeira e sobras do Windows Update.", why: "É o jeito mais rápido de liberar espaço sem risco.", care: "Seus arquivos pessoais não são tocados." },
  { k: "optall", icon: "", t: "Ligue os ajustes sem risco", where: ["home"], sel: "#hm-queue", level: "Seguro", time: "2 min",
    d: "O passo “Ligar ajustes sem risco” do Início liga todos de uma vez.", why: "É a forma mais rápida de deixar o Windows leve para jogos.", care: "Cria um ponto de restauração antes, e cada ajuste dá para desfazer no botão dele." },
  { k: "bloat", icon: "", t: "Tire o bloatware", where: ["apps", "bloat"], sel: "#rec", level: "Seguro", time: "3 min",
    d: "Remove apps de fábrica que ninguém usa.", why: "Libera espaço e tira coisa rodando à toa.", care: "Dá pra reinstalar pela Microsoft Store." },
  { k: "progs", icon: "", t: "Desinstale o que você não usa", where: ["apps", "progs"], sel: "#marksus", level: "Cuidado", time: "5 min",
    d: "Marque vários programas e desinstale em lote.", why: "Programas parados ocupam GBs.", care: "Só marque o que você reconhece. Cada desinstalador pede sua confirmação." },
  { k: "start", icon: "", t: "Limpe a inicialização", where: ["apps", "start"], sel: "#rec", level: "Seguro", time: "2 min",
    d: "Desliga o que abre junto com o Windows sem precisar.", why: "O PC liga mais rápido e sobra memória.", care: "Dá pra religar qualquer item depois." },
  { k: "space", icon: "", t: "Ache o que está comendo espaço", where: ["space", "files"], sel: "#scan", level: "Cuidado", time: "5 min",
    d: "Arquivos grandes, duplicados e downloads velhos, com aviso de risco.", why: "Costuma ser onde estão dezenas de GB.", care: "Tudo vai pra lixeira do Windows: dá pra recuperar." },
  { k: "power", icon: "", t: "Ajuste o plano de energia", where: ["system", "power"], sel: "#plans", level: "Seguro", time: "1 min",
    d: "Escolha entre economia e desempenho máximo.", why: "Em PC de mesa, Alto desempenho deixa tudo mais ágil.", care: "Em notebook, gasta mais bateria." },
  { k: "health", icon: "", t: "Confira a saúde do PC", where: ["protect", "health"], sel: "#rd", level: "Seguro", time: "2 min",
    d: "Saúde do disco e diagnóstico do Windows.", why: "Descobre problema antes de virar perda de dados.", care: "Se o disco der alerta, faça backup antes de tudo." },
  { k: "net", icon: "", t: "Melhore a internet", where: ["net", "net"], sel: "#n-dnstest", level: "Seguro", time: "3 min",
    d: "Teste o melhor DNS e confira o Wi-Fi e os drivers.", why: "Sites começam a abrir mais rápido (o ping dos jogos não muda).", care: "Trocar DNS é opcional e dá pra voltar ao automático." },
  { k: "sec", icon: "", t: "Ligue o vigia de temperatura (opcional)", where: ["protect", "security"], sel: "#sw-on", level: "Opcional", time: "2 min",
    d: "Baixa o clock sozinho se o PC esquentar demais.", why: "Protege notebooks e PCs que esquentam.", care: "Vem desligado: só funciona se você ligar." },
];

// ---- otimização guiada (professor): o que a ferramenta faz em uma frase + o que clicar. A chave é a mesma do PLAN.
const TUTOR = {
  quick: ["Apaga temporários, lixeira e sobras do Windows Update. Seus arquivos pessoais não são tocados.", "Clique em Limpar marcados."],
  bloat: ["São apps que vêm no Windows e quase ninguém usa. Tirar libera espaço e deixa o PC mais leve.", "Clique em Marcar recomendados e depois em Remover marcados."],
  progs: ["Lista seus programas, os maiores primeiro. O que você não usa só ocupa espaço.", "Marque só o que você reconhece e desinstale."],
  start: ["São os programas que ligam junto com o Windows. Menos coisas ligando = PC que liga mais rápido.", "Clique em Desligar os recomendados."],
  space: ["Acha os arquivos que mais pesam, com aviso de risco. Tudo vai pra lixeira, então dá pra voltar atrás.", "Clique em Procurar e apague os marcados como seguros."],
  power: ["O plano de energia decide se o PC economiza ou rende o máximo.", "Em PC de mesa, escolha Alto desempenho."],
  health: ["Confere se o disco está bom e se o Windows tem algum problema.", "Rode o diagnóstico e leia o resultado."],
  net: ["O DNS é a agenda da internet. Um mais rápido faz os sites abrirem antes.", "Clique em Testar DNS e veja qual responde melhor."],
  sec: ["Vigia a temperatura e baixa o clock sozinho se o PC esquentar demais. É opcional.", "Ligue o interruptor se o seu PC esquenta."],
};

// ---- professor: cartão flutuante que leva a cada tela, acende o botão e explica. O usuário clica no botão de verdade.
const Tutor = (() => {
  let i = 0, on = false, el = null;
  const total = PLAN.length;
  const doneCount = () => PLAN.filter((s) => HELP.done.includes(s.k)).length;
  function mark(k) { if (!HELP.done.includes(k)) { HELP.done = [...HELP.done, k]; helpSave(); } }
  function paint() {
    if (!el) return;
    if (i >= total) {
      el.innerHTML = `<div class="tt-head"><b>Pronto</b></div><div class="tt-text">Você passou por todas as etapas e fez ${doneCount()} de ${total}. ${doneCount() < total ? "As puladas ficam no plano da Ajuda, pra fazer quando quiser." : "Seu PC está mais leve."}</div>
        <div class="tt-acts"><button class="btn" id="tt-end">Concluir</button></div>`;
      $("#tt-end").onclick = stop;
      return;
    }
    const s = PLAN[i], t = TUTOR[s.k] || [s.d, ""];
    el.innerHTML = `<div class="tt-head"><b>Passo ${i + 1} de ${total}</b><button class="mini icon" id="tt-x" title="Sair" aria-label="Sair">${ICON("close")}</button></div>
      <div class="bar" style="margin:0 0 10px"><i style="width:${(i / total) * 100}%"></i></div>
      <div class="tt-title">${s.icon} ${esc(s.t)} <span class="pill ${s.level === "Seguro" ? "ok" : "care"}">${esc(s.level.toUpperCase())}</span></div>
      <div class="tt-text">${esc(t[0])}</div>${t[1] ? `<div class="tt-do">${esc(t[1])}</div>` : ""}
      <div class="tt-acts"><button class="mini" id="tt-pt">Mostrar</button><span style="flex:1"></span>
        <button class="mini" id="tt-bk" ${i === 0 ? "disabled" : ""}>Voltar</button><button class="mini" id="tt-sk">Pular</button>
        <button class="btn" id="tt-ok">Feito, próximo </button></div>`;
    $("#tt-x").onclick = stop;
    $("#tt-pt").onclick = () => goAndPoint(s.where, s.sel);
    $("#tt-bk").onclick = () => { i--; enter(); };
    $("#tt-sk").onclick = () => { i++; enter(); };
    $("#tt-ok").onclick = () => { mark(s.k); i++; enter(); };
  }
  function enter() {
    paint();
    if (i < total) goAndPoint(PLAN[i].where, PLAN[i].sel);
  }
  function start() {
    const first = PLAN.findIndex((s) => !HELP.done.includes(s.k));
    i = first < 0 ? 0 : first;
    on = true;
    helpToggle(false);
    if (!el) { el = document.createElement("div"); el.id = "tutor"; document.querySelector(".stage").append(el); }
    el.hidden = false;
    enter();
  }
  function stop() {
    on = false;
    if (el) el.hidden = true;
    if (current === "help") Pages.help.mount($(".page"));
  }
  return { start, stop, get on() { return on; } };
})();

const TOPICS = [
  ["O que é bloatware?", "São programas que já vêm instalados no Windows ou no PC novo (jogos de fábrica, propagandas, testes de antivírus) e quase ninguém usa. Ocupam espaço e às vezes rodam em segundo plano."],
  ["O que é DNS?", "É a “agenda telefônica” da internet: transforma o nome do site (google.com) no endereço dele. Se o DNS é lento, todo site demora um pouco mais pra começar a abrir."],
  ["Por que o app pede administrador?", "Mexer em serviços, no registro e em pastas do Windows exige permissão especial. O WebDark funciona sem administrador, mas algumas limpezas, reparos e ajustes ficam travados e aparecem com a etiqueta PRECISA DE ADMIN."],
  ["Posso desfazer o que o WebDark faz?", "Quase tudo. Apps removidos reinstalam pela Microsoft Store. Arquivos apagados vão pra lixeira do Windows. Cada ajuste tem o botão Desfazer pra voltar ao padrão, e o app cria um ponto de restauração antes de mexer no sistema (como administrador)."],
  ["O que é o ponto de restauração?", "Uma “foto” das configurações do Windows num momento. Se algo der errado, você volta pra essa foto pela Restauração do Sistema do Windows."],
  ["Posso desligar a hibernação?", "Pode. O arquivo dela ocupa vários GB. Você perde o Iniciar Rápido e a hibernação, mas desligar e suspender continuam normais."],
  ["O que é TRIM?", "Um aviso que o Windows manda pro SSD dizendo quais partes estão livres. Com ele ligado o SSD mantém a velocidade com o tempo."],
  ["Meu PC está esquentando. E agora?", "Limpe a poeira, deixe as saídas de ar livres e use a aba Temperatura (em Saúde): ela baixa o clock sozinho quando passa da temperatura que você definir (vem desligada)."],
  ["A limpeza do Início é segura?", "Sim. Ela mostra a lista antes, só apaga temporários, cache, lixeira e restos de atualização. Nunca toca em documentos, fotos, senhas ou programas instalados."],
  ["Uma pasta ou arquivo está como “NÃO APAGUE”. Por quê?", "O app reconheceu que ele é parte do Windows ou de um programa em uso. Apagar pode quebrar o sistema, por isso fica trancado."],
];

// ---- mostrar onde fica o botão (acende e rola até ele)
function pointTo(sel) {
  const el = sel && document.querySelector(sel);
  if (!el) { toast("Esse item só aparece depois de usar a tela (ou ainda está carregando)."); return false; }
  el.scrollIntoView({ block: "center", behavior: "smooth" });
  el.classList.remove("hint-ring");
  void el.offsetWidth;
  el.classList.add("hint-ring");
  setTimeout(() => el.classList.remove("hint-ring"), 3600);
  return true;
}
function goAndPoint(where, sel) {
  go(where[0], where[1]);
  if (sel) setTimeout(() => pointTo(sel), 900);
}

// ---- painel flutuante (dicas da tela atual)
let HELP = { done: [], open: false };
const helpSave = () => api.help_save({ done: HELP.done });

function helpRefresh() {
  const panel = document.getElementById("helppanel");
  if (!panel) return;
  const tip = TIPS[current];
  const body = tip ? `<div class="hp-intro">${esc(tip[1])}</div>${tip[2].map(([t, d, sel], i) => `<div class="hp-item"><b>${esc(t)}</b><div>${esc(d)}</div>
      ${sel ? `<button class="mini" data-pt="${esc(sel)}">Mostrar onde fica</button>` : ""}</div>`).join("")}`
    : '<div class="hp-intro">Escolha uma tela no menu e eu explico o que cada botão faz.</div>';
  panel.innerHTML = `<div class="hp-head"><b>${esc(tip ? tip[0] : "Ajuda")}</b><button class="mini icon" id="hp-x" title="Fechar" aria-label="Fechar">${ICON("close")}</button></div>
    <div class="hp-body">${body}</div><div class="hp-foot"><button class="ghost" id="hp-all">Abrir a Central de ajuda</button></div>`;
  $("#hp-x").onclick = () => helpToggle(false);
  $("#hp-all").onclick = () => { helpToggle(false); go("help"); };
  $$("[data-pt]", panel).forEach((b) => (b.onclick = () => pointTo(b.dataset.pt)));
}
function helpToggle(open) {
  HELP.open = open === undefined ? !HELP.open : open;
  document.getElementById("helppanel").hidden = !HELP.open;
  document.getElementById("helpfab").classList.toggle("on", HELP.open);
  if (HELP.open) helpRefresh();
}
(() => {
  const stage = document.querySelector(".stage");
  document.getElementById("helpfab").onclick = () => helpToggle();   // botão "Dicas" da barra de topo
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && HELP.open) helpToggle(false); });
  const panel = document.createElement("div");
  panel.id = "helppanel"; panel.hidden = true;
  stage.append(panel);
})();

// ---- tela Ajuda: plano + perguntas
Pages.help = (() => {
  const progress = () => `${PLAN.filter((s) => HELP.done.includes(s.k)).length} de ${PLAN.length} feitos`;
  function paint() {
    const box = $("#planbox");
    if (!box) return;
    $("#planprog").textContent = progress();
    $("#planbar").style.width = (PLAN.filter((s) => HELP.done.includes(s.k)).length / PLAN.length) * 100 + "%";
    box.innerHTML = PLAN.map((s, i) => `<div class="card step ${HELP.done.includes(s.k) ? "done" : ""}" data-k="${s.k}">
      <div class="num">${HELP.done.includes(s.k) ? '<i class="tick"></i>' : i + 1}</div>
      <div style="flex:1;min-width:0"><b>${s.icon} ${esc(s.t)}</b> <span class="pill ${s.level === "Seguro" ? "ok" : "care"}">${esc(s.level.toUpperCase())}</span> <span class="muted">• ${esc(s.time)}</span>
        <div>${esc(s.d)}</div><div class="muted">Pra quê: ${esc(s.why)} • Cuidado: ${esc(s.care)}</div></div>
      <div class="acts" style="opacity:1;flex-direction:column;align-items:stretch"><button class="btn" data-go="${s.k}">Ir pra lá</button>
        <button class="mini" data-done="${s.k}">${HELP.done.includes(s.k) ? "Desmarcar" : "Marcar como feito"}</button></div></div>`).join("");
  }
  function paintTopics() {
    const q = ($("#hq").value || "").toLowerCase(), box = $("#topics");
    const list = TOPICS.filter(([t, d]) => !q || (t + " " + d).toLowerCase().includes(q));
    box.innerHTML = list.length ? list.map(([t, d]) => `<details class="card topic"><summary>${esc(t)}</summary><div class="muted" style="margin-top:8px;font-size: 14px">${esc(d)}</div></details>`).join("")
      : '<div class="muted">Nada com essa palavra. Tente outra.</div>';
  }
  return {
    mount(el) {
      el.innerHTML = `<div><h1>Ajuda e dicas</h1><div class="muted">Sem pressa e sem obrigação. Use o plano abaixo no seu ritmo, ou clique no de qualquer tela pra entender cada botão dela.</div></div>
        <div class="scroll">
          <div class="card tutorcta"><div style="flex:1"><b>Otimização guiada</b><div class="muted">Eu levo você a cada ferramenta, explico em uma frase o que ela faz e você otimiza o PC enquanto aprende.</div></div>
            <button class="btn" id="tutgo">Me guie</button></div>
          <h2>Plano de otimização <span class="muted" id="planprog" style="font-weight:400"></span></h2>
          <div class="bar" style="margin:0"><i id="planbar"></i></div>
          <div id="planbox" style="display:flex;flex-direction:column;gap:10px"></div>
          <h2>Perguntas comuns</h2>
          <div class="fld"><input class="search" id="hq" placeholder="Buscar: DNS, bloatware, administrador…" style="flex:none"></div>
          <div id="topics" style="display:flex;flex-direction:column;gap:8px"></div>
        </div>`;
      $("#hq").oninput = paintTopics;
      $("#tutgo").onclick = () => Tutor.start();
      $("#planbox").onclick = (e) => {
        const g = e.target.dataset.go, d = e.target.dataset.done;
        if (g) { const s = PLAN.find((x) => x.k === g); goAndPoint(s.where, s.sel); }
        if (d) { HELP.done = HELP.done.includes(d) ? HELP.done.filter((x) => x !== d) : [...HELP.done, d]; helpSave(); paint(); }
      };
      paint(); paintTopics();
    },
  };
})();

// o progresso do plano vem do arquivo de preferências
(async () => { try { const s = await api.help_state(); HELP.done = Array.isArray(s.done) ? s.done : []; if (current === "help") Pages.help.mount($(".page")); } catch (e) { /* sem ponte ainda */ } })();
