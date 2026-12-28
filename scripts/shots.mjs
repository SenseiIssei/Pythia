// The README's pictures, taken from the running app: docs/img/app-*.png and the
// banner hero.png. Orders in them use practice money; nothing is confirmed.
//
//   npm run server                      (a fresh state file and no keys)
//   npm run dev                         (with VITE_PYTHIA_SERVER, see README)
//   CHROME_PATH=... npm run shots       (SHOT_URL if it is not port 5174)
//
// CHROME_PATH is a Chromium binary. Playwright's cached one starts headless
// reliably on Windows, where Edge hands off to a running instance:
// %LOCALAPPDATA%/ms-playwright/chromium-<build>/chrome-win64/chrome.exe.
import puppeteer from "puppeteer-core";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const CHROME = process.env.CHROME_PATH;
if (!CHROME) {
  console.error("Set CHROME_PATH to a Chromium or Chrome executable (see the comment in scripts/shots.mjs).");
  process.exit(1);
}
const BASE = process.env.SHOT_URL || "http://localhost:5174";
const OUT = process.env.SHOT_OUT || "docs/img";
const only = process.argv.slice(2);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const open = async (page, label, wait) => {
  await page.evaluate((l) => [...document.querySelectorAll("nav button, aside button")].find((b) => b.textContent.trim() === l)?.click(), label);
  await sleep(wait);
};
const press = (page, label, scope = "main") =>
  page.evaluate(
    (l, s) => [...document.querySelectorAll(`${s} button, ${s} [role=radio], ${s} [role=tab]`)].find((b) => b.offsetParent && b.textContent.trim() === l)?.click(),
    label,
    scope,
  );
/** Types into the visible field with this label. */
const fill = (page, label, value) =>
  page.evaluate(
    (l, v) => {
      const field = [...document.querySelectorAll("main label")].find((x) => x.offsetParent && x.textContent.trim().startsWith(l));
      const input = field?.control ?? field?.querySelector("input");
      if (!input) throw new Error(`no field ${l}`);
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, v);
      input.dispatchEvent(new Event("input", { bubbles: true }));
    },
    label,
    value,
  );
/** The last price in the order window. */
const price = (page) => page.evaluate(() => Number(/Last price\s*\$([\d,.]+)/.exec(document.querySelector("main").innerText)[1].replace(/,/g, "")));

const SHOTS = {
  "app-trade": async (page) => {
    await open(page, "Chart", 5000);
    await press(page, "15m");
    await press(page, "Buy");
    await sleep(3000);
    await fill(page, "Amount in", "250");
    const p = await price(page);
    await fill(page, "Stop-loss", (p * 0.985).toFixed(0));
    await fill(page, "Target", (p * 1.03).toFixed(0));
  },
  "app-preview": async (page) => {
    await open(page, "Trade", 3000);
    await fill(page, "Amount in", "250");
    const p = await price(page);
    await fill(page, "Stop-loss", (p * 0.985).toFixed(0));
    await fill(page, "Target", (p * 1.03).toFixed(0));
    await press(page, "Check the order");
    await sleep(2500);
  },
  "app-scanner": async (page) => {
    await open(page, "Scanner", 3000);
    await page.waitForFunction(() => !/Reading \d+ of/.test(document.querySelector("main").innerText), { timeout: 60000 });
    await sleep(1500);
  },
  "app-connect": async (page) => open(page, "Connect", 2500),
};

/** The banner: the name, one sentence and the chart picture beside it. */
async function hero(browser) {
  const page = await browser.newPage();
  await page.setViewport({ width: 1200, height: 420, deviceScaleFactor: 1.8 });
  const img = readFileSync(join(OUT, "app-trade.png")).toString("base64");
  await page.setContent(`<body style="margin:0;width:1200px;height:420px;overflow:hidden;background:#0b0b0d;color:#fff;font-family:'Segoe UI',system-ui,sans-serif;position:relative">
    <div style="position:absolute;left:56px;top:92px;width:430px">
      <div style="font-size:64px;font-weight:700;letter-spacing:-.02em;line-height:1">Pythia</div>
      <div style="font-size:26px;line-height:1.35;margin-top:22px;color:#e6e6ea">Trade your own accounts<br>from one free app.</div>
      <div style="font-size:16px;line-height:1.6;margin-top:22px;color:#9a9aa3">Coins, US shares and ETFs. Chart, scanner, alerts, journal.<br>Open source, on Windows, macOS and Linux.</div>
    </div>
    <div style="position:absolute;left:530px;top:44px;width:760px;height:460px;overflow:hidden;border-radius:14px;outline:1px solid #2a2a30">
      <img src="data:image/png;base64,${img}" style="position:absolute;left:-167px;top:-112px;width:940px">
    </div>
  </body>`);
  await sleep(400);
  await page.screenshot({ path: join(OUT, "hero.png") });
  await page.close();
}

const profile = mkdtempSync(join(tmpdir(), "pythia-shot-"));
const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: true,
  userDataDir: profile, // its own profile, so no running browser is touched
  args: ["--force-color-profile=srgb", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--lang=en-US"],
  defaultViewport: { width: 1440, height: 900 },
});
try {
  const page = await browser.newPage();
  await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: "dark" }]);
  // Past the notices of a first start, with practice money.
  await page.evaluateOnNewDocument(() => {
    localStorage.setItem("pythia.legal.ack.v1", "1");
    localStorage.setItem("pythia.onboarding.v1", "1");
    localStorage.setItem("pythia.account", "paper");
  });
  for (const [name, go] of Object.entries(SHOTS)) {
    if (only.length && !only.includes(name)) continue;
    // Not "networkidle": the app keeps lines to the exchanges open.
    await page.goto(BASE, { waitUntil: "load", timeout: 30000 });
    await sleep(4000);
    await go(page);
    await sleep(600);
    await page.screenshot({ path: join(OUT, `${name}.png`) });
    console.log("captured", name);
  }
  if (!only.length || only.includes("hero")) {
    await hero(browser);
    console.log("captured hero");
  }
} finally {
  await browser.close();
  rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
}
