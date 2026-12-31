// Telas-mãe com abas. O id de cada aba é único no app inteiro (o OWNER do core.js e as dicas da Ajuda usam esse id).

// ---- Otimização
Pages.fps = makeGroup("FPS", "O que tira FPS e deixa o jogo engasgando. Tudo dá para desfazer.", [
  ["fpsadj", "Ajustes", Pages.fpsadj],
].concat(Pages.game ? [["game", "Verificação", Pages.game]] : []));

Pages.system = makeGroup("Sistema", "CPU, interface, plano de energia e clock.", [
  ["sysadj", "Ajustes", Pages.sysadj],
  ["power", "Energia e clock", Pages.power],
]);

Pages.mem = makeGroup("Memória", "Veja o uso da RAM e ajuste como o Windows usa a memória.", [
  ["mem", "Uso e programas", Pages.memuse],
  ["memadj", "Ajustes", Pages.memadj],
]);

Pages.net = makeGroup("Rede", "DNS, Wi-Fi, drivers e ajustes de rede. Tudo dá para desfazer.", [
  ["net", "Conexão", Pages.netconn],
  ["netadj", "Ajustes", Pages.netadj],
]);

// ---- Sistema
Pages.space = makeGroup("Limpeza", "Limpe o lixo e descubra o que está comendo o seu disco. Tudo com aviso de risco antes de apagar.", [
  ["clean", "Limpeza", Pages.clean],
  ["dirs", "Pastas", SpaceTabs.dirs],
  ["files", "Arquivos grandes", SpaceTabs.files],
  ["dups", "Duplicados", SpaceTabs.dups],
  ["dl", "Downloads antigos", SpaceTabs.dl],
  ["drv", "Drivers", SpaceTabs.drv],
]);

Pages.apps = makeGroup("Apps", "Desinstale o que você não usa, tire o que vem de fábrica e escolha o que liga com o Windows.", [
  ["progs", "Programas instalados", Pages.progs],
  ["idleapps", "Sem uso", Pages.idleapps],
  ["bloat", "Bloatware", Pages.bloat],
  ["start", "Inicialização", Pages.start],
]);

Pages.protect = makeGroup("Saúde", "Veja se o PC está bem, vigie a temperatura e ache quem está pesando.", [
  ["health", "Saúde", Pages.health],
  ["security", "Temperatura", Pages.security],
  ["proc", "Processos", Pages.proc],
  ["travadas", "Travadas", Pages.travadas],
  ["bench", "Benchmark", Pages.bench],
  ["live", "Ao vivo e ficha", Pages.live],
]);
