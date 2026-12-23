import * as playwright from "playwright";

const engine = process.env.BROWSER_QUALITY_ENGINE;
const browser = await playwright[engine].launch();
const paths = ["/destination/", "/", "/compare/"];
for (const port of [8000, 8001, 8000, 8001]) {
  const result = { port, visits: 0, stalled: [], counts: {}, duplicates: {} };
  const end = Date.now() + 60000;
  while (Date.now() < end && result.stalled.length < 6) {
    const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    const page = await context.newPage();
    const pending = new Map();
    page.on("request", (r) => pending.set(r, r.url()));
    page.on("requestfinished", (r) => pending.delete(r));
    page.on("requestfailed", (r) => pending.delete(r));
    for (const path of paths) {
      result.visits += 1;
      try {
        await page.goto(`http://127.0.0.1:${port}${path}`, {
          waitUntil: "networkidle",
          timeout: 8000,
        });
        const names = await page.evaluate(() =>
          performance
            .getEntriesByType("resource")
            .map((e) => `${e.initiatorType} ${new URL(e.name).pathname.split("/").pop()}`),
        );
        const key = `${path} ${names.length + 1}`;
        result.counts[key] = (result.counts[key] ?? 0) + 1;
        if (path === "/") {
          const list = names.sort().join(", ");
          result.duplicates[list] = (result.duplicates[list] ?? 0) + 1;
        }
      } catch {
        result.stalled.push(`${path} pending: ${[...pending.values()].join(" ")}`);
      }
    }
    await context.close();
  }
  console.log(`PROBE ${engine} ${JSON.stringify(result)}`);
}
await browser.close();
