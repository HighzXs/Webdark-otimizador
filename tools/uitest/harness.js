// Uso: node tools/uitest/harness.js [--slow N] [--cpu N] [--w 1280 --h 800] [--shots dir] [--script arquivo.js]
// Serve web/ por file://, injeta a Api falsa e os mocks, abre o app e devolve erros do console.
// --script: módulo que exporta async (page, h) => {...}; h tem go(id), tab(n), shot(nome), sleep(ms), errors.
const { chromium } = require("playwright");
const fs = require("fs"), path = require("path");
const arg = (k, d) => { const i = process.argv.indexOf("--" + k); return i > 0 ? process.argv[i + 1] : d; };
const ROOT = path.resolve(__dirname, "../..");
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: +arg("w", 1280), height: +arg("h", 800) } });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") errors.push(m.type() + ": " + m.text()); });
  await page.addInitScript(`window.__API_SLOW=${+arg("slow", 1)};`);
  await page.addInitScript({ path: path.join(__dirname, "fakeapi.js") });
  for (const f of fs.readdirSync(path.join(__dirname, "mocks")).sort()) await page.addInitScript({ path: path.join(__dirname, "mocks", f) });
  if (+arg("cpu", 1) > 1) { const c = await page.context().newCDPSession(page); await c.send("Emulation.setCPUThrottlingRate", { rate: +arg("cpu", 1) }); }
  await page.goto("file://" + path.join(ROOT, "web/index.html"));
  await page.waitForTimeout(1500);
  const shots = arg("shots", "/tmp/uitest-shots"); fs.mkdirSync(shots, { recursive: true });
  const h = {
    errors, sleep: (ms) => page.waitForTimeout(ms),
    go: async (id) => { await page.evaluate((i) => go(i), id); await page.waitForTimeout(900); },
    tab: async (n) => { await page.locator(".tabs button, [role=tab]").nth(n).click(); await page.waitForTimeout(700); },
    shot: (n) => page.screenshot({ path: path.join(shots, n + ".png") }),
  };
  const script = arg("script");
  if (script) await require(path.resolve(script))(page, h);
  else {
    const ids = await page.evaluate(() => NAV.filter((n) => typeof n !== "string" && Pages[n[0]]).map((n) => n[0]));
    for (const id of ids) { await h.go(id); await h.sleep(1500); await h.shot(id); }
  }
  const unm = await page.evaluate(() => [...window.__unmocked]);
  console.log(JSON.stringify({ errors, unmocked: unm }, null, 1));
  await browser.close();
})();
