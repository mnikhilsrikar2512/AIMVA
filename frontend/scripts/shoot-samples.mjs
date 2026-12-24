// Photographs the sample websites for the landing page (see scripts/make_samples.py). Uses the Chrome already installed.
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import { chromium } from "@playwright/test";

const out = process.argv[2], pub = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "public");
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ channel: "chrome" });
const shoot = async (key, name, width, height) => {
  const page = await (await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1.5, reducedMotion: "reduce" })).newPage();
  await page.route("http://samples.local/**", (r) => r.fulfill({ path: path.join(pub, new URL(r.request().url()).pathname) }));
  await page.goto(`http://samples.local/samples/${key}.html`, { waitUntil: "load" });
  await page.addStyleTag({ content: "#aimva-sample,#am-dock,#am-bar,#am-progress{display:none!important}" });
  await page.evaluate(async () => { await document.fonts.ready; await Promise.all([...document.images].map((i) => { i.loading = "eager"; return i.decode().catch(() => {}); })); });
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(out, `${key}-${name}.png`), fullPage: true });
  await page.close();
};
const keys = fs.readdirSync(path.join(pub, "samples")).filter((f) => f.endsWith(".html")).map((f) => f.slice(0, -5));
await Promise.all(keys.flatMap((k) => [shoot(k, "wide", 1280, 800), shoot(k, "phone", 390, 844)]));
await browser.close();
