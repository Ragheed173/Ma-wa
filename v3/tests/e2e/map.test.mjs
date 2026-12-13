// Browser tests for the public Verified Update Map. Run: node v3/tests/e2e/map.test.mjs (server started by run.sh)
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const BASE = process.env.BASE_URL || "http://127.0.0.1:8765";
const browser = await chromium.launch();
let passed = 0, total = 0;
async function test(name, fn, opts = {}) {
  total += 1;
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  try {
    await fn(page);
    assert.deepEqual(errors, [], "console/page errors");
    passed += 1;
    console.log("ok -", name);
  } catch (e) {
    console.error("FAIL -", name, "\n", e.message);
    process.exitCode = 1;
  } finally {
    await ctx.close();
  }
}
const cell = (page, region) => page.locator("#table tbody tr", { hasText: region }).locator("td").nth(1).innerText();
const ready = async (page) => { await page.goto(BASE + "/v3/map"); await page.waitForSelector("#map path"); };

await test("shows release stamp, 11 governorates and the verified-update note", async (page) => {
  await ready(page);
  assert.match(await page.locator("#asof").innerText(), /release r1/);
  assert.equal(await page.locator("#map path").count(), 11);
  assert.match(await page.locator("#mode").innerText(), /not real-time/);
  assert.match(await page.locator("#unitnote").innerText(), /not additive/);
});

await test("regions that are not governorates get their own visible table with values", async (page) => {
  await ready(page);
  await page.selectOption("#source", "synthetic-a");
  const regional = (r) => page.locator("#regional tbody tr", { hasText: r }).locator("td").nth(1).innerText();
  assert.equal(await regional("Gaza Strip"), "2");
  assert.match(await page.locator("#h-regional").innerText(), /not assigned to a governorate/i);
  await page.selectOption("#measure", "structures");
  assert.equal(await regional("Gaza Strip"), "11");
  await page.selectOption("#source", "synthetic-b");   // nothing regional there: table hidden
  await page.waitForSelector("#regional-box", { state: "hidden" });
});

await test("values are per source and never summed across sources", async (page) => {
  await ready(page);
  await page.selectOption("#source", "synthetic-a");
  assert.equal(await cell(page, "Jenin"), "2");   // 2 records in Jenin from source A only
  await page.selectOption("#measure", "structures");
  assert.equal(await cell(page, "Jenin"), "5");   // 2 + 3 structures
  await page.selectOption("#source", "synthetic-b");
  await page.selectOption("#measure", "structures");
  assert.equal(await cell(page, "Jenin"), "100"); // source B alone, not 105
});

await test("missing values stay 'no value', not zero", async (page) => {
  await ready(page);
  assert.equal(await cell(page, "Ramallah"), "no value");
});

await test("month range filters the aggregation", async (page) => {
  await ready(page);
  await page.selectOption("#source", "synthetic-a");
  await page.selectOption("#measure", "structures");
  await page.selectOption("#from", "2026-02");
  assert.equal(await cell(page, "Jenin"), "no value");
  assert.equal(await cell(page, "Tulkarm"), "4");
});

await test("replay walks months and ends on the last one", async (page) => {
  await ready(page);
  await page.selectOption("#source", "synthetic-a");
  await page.click("#play");
  await page.waitForFunction(() => document.getElementById("play").textContent === "Replay", null, { timeout: 8000 });
  assert.equal(await page.inputValue("#to"), "2026-03");
});

await test("Arabic switches to RTL with Arabic governorate names", async (page) => {
  await ready(page);
  await page.click("#lang");
  assert.equal(await page.evaluate(() => document.documentElement.dir), "rtl");
  assert.equal(await page.evaluate(() => document.documentElement.lang), "ar");
  assert.match(await page.locator("#title").innerText(), /خريطة التحديثات الموثقة/);
  assert.ok((await page.locator("#table tbody").innerText()).includes("جنين"));
  assert.match(await page.locator("#unitnote").innerText(), /لا تُجمع/);
});

await test("dark mode toggles theme", async (page) => {
  await ready(page);
  await page.click("#theme");
  assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "dark");
});

await test("mobile layout has no horizontal overflow", async (page) => {
  await ready(page);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  assert.ok(overflow <= 0, `overflow ${overflow}px`);
}, { viewport: { width: 375, height: 700 } });

await test("picks up a newly published release by polling", async (page) => {
  await page.clock.install();
  await ready(page);
  assert.match(await page.locator("#asof").innerText(), /release r1/);
  await page.request.get(BASE + "/__test/publish2");
  await page.clock.fastForward(5 * 60 * 1000 + 1000);
  await page.waitForFunction(() => /release r2/.test(document.getElementById("asof").textContent), null, { timeout: 8000 });
});

await test("page has no inline script or style (strict CSP holds)", async (page) => {
  const res = await page.goto(BASE + "/v3/map");
  assert.match(res.headers()["content-security-policy"], /script-src 'self'/);
  assert.equal(await page.locator("script:not([src])").count(), 0);
});

await browser.close();
console.log(`${passed} of ${total} browser tests passed`);
