// Every page, at every common screen width, in every browser engine: nothing may stick out sideways (no sideways
// scroll on the page, no element running off the screen unless it sits inside its own scrolling or clipped box).
import { expect, test } from "@playwright/test";

const WIDTHS = [320, 375, 414, 768, 1024, 1280, 1440, 1920];
const PUBLIC = ["/", "/tour", "/pricing", "/use-cases", "/use-cases/local-businesses", "/privacy", "/terms", "/contact", "/login", "/signup", "/forgot", "/no-such-page"];
const APP = ["/app", "/app/projects", "/app/leads", "/app/pages", "/app/pictures", "/app/videos", "/app/campaigns/meta", "/app/calls",
  "/app/whatsapp", "/app/analytics", "/app/settings", "/app/brand", "/app/results", "/app/calendar", "/app/web-address"];
const DEMO = { email: "solo@aimva-demo.example.com", password: "Demo-pass-2026!" };

/** Runs in the page: how far the page scrolls sideways, and which visible elements run off the screen. */
function sideways() {
  const vw = document.documentElement.clientWidth;
  // Inside its own sideways scroller (a chip row) or a small clipped box (a marquee, a card) is fine. The page-level
  // wrappers clip too (html, body, the site frame, the app's scroll area), but there a cut-off element is a bug.
  const inOwnBox = (el) => {
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
      if (p.matches(".mk, #app-scroll")) continue;
      const ox = getComputedStyle(p).overflowX;
      if (/(auto|scroll|hidden|clip)/.test(ox) && p.getBoundingClientRect().right <= vw + 1) return true;
    }
    return false;
  };
  const off = [];
  for (const el of document.querySelectorAll("body *")) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height || getComputedStyle(el).visibility === "hidden" || el.closest('[aria-hidden="true"], canvas, svg')) continue;
    if ((r.right > vw + 2 || r.left < -2) && !inOwnBox(el)) off.push(`<${el.tagName.toLowerCase()} class="${String(el.className).slice(0, 80)}"> ${Math.round(r.left)}..${Math.round(r.right)}px`);
  }
  return { scroll: document.documentElement.scrollWidth - vw, off: off.slice(0, 8) };
}

async function check(page, path, width) {
  await page.setViewportSize({ width, height: width < 768 ? 800 : 900 });
  await page.goto(path, { waitUntil: "load" });
  // Wait for data to arrive, but not forever: the app keeps a live connection open, which WebKit counts as busy.
  await page.waitForLoadState("networkidle", { timeout: 5_000 }).catch(() => {});
  await page.waitForTimeout(800);  // entrance animations settle
  // A page that never answers is frozen (a render loop, a stuck script): report that plainly instead of timing out.
  const r = await Promise.race([page.evaluate(sideways), page.waitForTimeout(15_000).then(() => null)]);
  if (!r) {
    expect.soft(null, `${path} at ${width}px froze (the page stopped responding). Console: ${(page._aimvaLog || []).slice(-8).join(" | ")}`).not.toBeNull();
    return false;
  }
  expect.soft(r.off, `${path} at ${width}px has things running off the screen`).toEqual([]);
  expect.soft(r.scroll, `${path} at ${width}px scrolls sideways by ${r.scroll}px`).toBeLessThanOrEqual(1);
  return true;
}

/** Keeps the page's errors and console warnings, so a failure says what the page complained about. */
function listen(page) {
  page._aimvaLog = [];
  page.on("pageerror", (e) => page._aimvaLog.push(`error: ${e.message}`));
  page.on("console", (m) => ["error", "warning"].includes(m.type()) && page._aimvaLog.push(`${m.type()}: ${m.text().slice(0, 200)}`));
}

for (const width of WIDTHS) {
  test(`public pages at ${width}px`, async ({ page }) => {
    listen(page);
    for (const path of PUBLIC) await check(page, path, width);
  });
}

test.describe("app", () => {
  test.skip(!!process.env.NO_BACKEND, "no backend running");
  let state;
  test.beforeAll(async ({ browser }) => {
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    await page.goto("/login");
    await page.fill("input[type=email]", DEMO.email);
    await page.fill("input[type=password]", DEMO.password);
    await page.keyboard.press("Enter");
    await page.waitForURL(/\/(app|start)/, { timeout: 20_000 });
    state = await ctx.storageState();
    await ctx.close();
  });
  // One test per app page (all widths inside), so a slow page can't starve the others of time.
  for (const path of APP) {
    test(`${path} at every width`, async ({ browser }) => {
      // Service workers off: in WebKit's test build, the Settings page asking for the phone-alerts registration
      // left the page unable to run test scripts (every width "froze", nothing logged). The service worker only
      // does phone alerts and install, so it has no bearing on layout.
      const ctx = await browser.newContext({ storageState: state, serviceWorkers: "block" });
      for (const width of WIDTHS) {
        // A fresh tab per width, so one frozen width can't hide the rest.
        const page = await ctx.newPage();
        listen(page);
        await check(page, path, width);
        await page.close({ runBeforeUnload: false }).catch(() => {});
      }
      await ctx.close();
    });
  }
});
