// Cross-browser layout check (owner 2026-11-22: "the website should work on any screen size and any browser").
// Runs every public page and every app page at eight widths, in Chromium (Chrome, Edge, Samsung Internet), WebKit
// (Safari on Mac and every iPhone/iPad browser) and Firefox. Run locally: start the backend (seeded) and then
// `npm run test:layout`. CI does the same in .github/workflows/ci.yml.
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  timeout: 120_000,
  retries: 0,
  fullyParallel: true,
  workers: process.env.CI ? 2 : 4,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { baseURL: process.env.BASE_URL || "http://localhost:4173", trace: "off", screenshot: "only-on-failure" },
  webServer: process.env.BASE_URL ? undefined : { command: "npm run preview -- --port 4173 --strictPort", port: 4173, reuseExistingServer: true },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "webkit", use: { ...devices["Desktop Safari"] } },
    { name: "firefox", use: { ...devices["Desktop Firefox"] } },
  ],
});
