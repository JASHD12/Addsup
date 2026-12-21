// T410: browser test of the site and an accessibility pass (axe-core), on the demo snapshot.
//
//   ADDSUP_URL=http://127.0.0.1:7860 node site.test.mjs [--screenshots ../../docs/launch]
//
// The API must be running (uvicorn addsup.api:app with ADDSUP_SNAPSHOT=demo).

import { readFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { strict as assert } from "node:assert";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const axeSource = readFileSync(require.resolve("axe-core/axe.min.js"), "utf8");

const BASE = process.env.ADDSUP_URL ?? "http://127.0.0.1:7860";
const shotsAt = process.argv.indexOf("--screenshots");
const SHOTS = shotsAt > 0 ? process.argv[shotsAt + 1] : null;
if (SHOTS) mkdirSync(SHOTS, { recursive: true });

const results = [];
async function check(name, fn) {
  try {
    await fn();
    results.push(["ok", name]);
  } catch (e) {
    results.push(["FAIL", `${name}: ${e.message}`]);
  }
}

async function axe(page) {
  await page.addScriptTag({ content: axeSource });
  return page.evaluate(async () => {
    const r = await window.axe.run(document, { runOnly: ["wcag2a", "wcag2aa", "wcag21aa"] });
    return r.violations.map((v) => ({ id: v.id, impact: v.impact, nodes: v.nodes.length }));
  });
}

const browser = await chromium.launch();
try {
  for (const [label, viewport] of [["phone", { width: 360, height: 800 }], ["desktop", { width: 1280, height: 900 }]]) {
    const page = await browser.newPage({ viewport, deviceScaleFactor: SHOTS ? 2 : 1 });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto(BASE + "/", { waitUntil: "networkidle" });

    await check(`${label}: first screen shows two filed values`, async () => {
      await page.waitForSelector("#first-values .value");
      assert.equal(await page.locator("#first-values .value").count(), 2);
      assert.match(await page.locator("#first-note").innerText(), /Invented demo/);
    });

    await check(`${label}: no horizontal scrolling`, async () => {
      const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      assert.ok(over <= 1, `page is ${over}px wider than the window`);
    });

    await check(`${label}: facts table lists versions with filings`, async () => {
      await page.waitForSelector("#facts-table tbody tr");
      assert.ok((await page.locator("#facts-table a").count()) > 0);
    });

    if (SHOTS) await page.screenshot({ path: `${SHOTS}/${label}-first-screen.png` });

    await check(`${label}: checking a text gives verdicts`, async () => {
      await page.fill("#check-company", "EXMP");
      await page.fill("#check-text", "EXMP's diluted EPS for fiscal 2024 was $16.80, and revenue for fiscal 2024 was $1 billion.");
      await page.click("#check-form button");
      await page.waitForSelector("#check-result table");
      assert.ok((await page.locator("#check-result .status-verified").count()) >= 1);
      assert.ok((await page.locator("#check-result .status-contradicted").count()) >= 1);
    });

    if (SHOTS) {
      await page.locator("#check").screenshot({ path: `${SHOTS}/${label}-check.png` });
      await page.locator("#answer").screenshot({ path: `${SHOTS}/${label}-answer.png` });
    }

    await check(`${label}: recorded answer renders its trace`, async () => {
      await page.waitForSelector("#answer-body details");
    });

    await check(`${label}: Study 3 says it has not run, with no number`, async () => {
      const t = await page.textContent("#serving-note");
      assert.match(t, /has not run yet/);
      assert.equal(await page.locator("#serving-body table").count(), 0);
    });

    await check(`${label}: no serious or critical accessibility violations`, async () => {
      const v = (await axe(page)).filter((x) => x.impact === "serious" || x.impact === "critical");
      assert.deepEqual(v, []);
    });

    await check(`${label}: no script errors`, async () => assert.deepEqual(errors, []));
    await page.close();
  }

  await check("offline: recorded pages load from the service worker", async () => {
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    await page.goto(BASE + "/", { waitUntil: "networkidle" });
    await page.evaluate(() => navigator.serviceWorker.ready);
    await page.reload({ waitUntil: "networkidle" });
    await ctx.setOffline(true);
    await page.reload();
    await page.waitForSelector("#first-values .value", { timeout: 5000 });
    await ctx.close();
  });
} finally {
  await browser.close();
}

for (const [s, n] of results) console.log(`${s.padEnd(4)} ${n}`);
process.exit(results.some(([s]) => s !== "ok") ? 1 : 0);
