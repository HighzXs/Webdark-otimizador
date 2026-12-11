# Teste da interface sem Windows

Abre `web/index.html` no Chromium do Playwright com uma Api falsa (`fakeapi.js`) no lugar do pywebview.

    node tools/uitest/harness.js                       # passa por todas as telas, salva prints em /tmp/uitest-shots
    node tools/uitest/harness.js --cpu 4 --slow 5      # CPU 4x mais lenta e Python 5x mais lento
    node tools/uitest/harness.js --w 1024 --h 640      # janela pequena
    node tools/uitest/harness.js --script meu_teste.js # roteiro próprio: module.exports = async (page, h) => {...}

As respostas falsas ficam em `mocks/` (um arquivo por grupo de telas). Mock é `MOCK.metodo = valor` ou uma função;
para avisos do Python use `emit("evento", dados, atrasoMs)`. Métodos sem mock voltam `null` e aparecem em `unmocked`.
