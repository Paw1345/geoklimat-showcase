// Playwright is the product tester (plan step U4). Run from e2e/: npx playwright test
const { defineConfig } = require("playwright/test");

if (process.env.E2E_SEEDED === "1" &&
    (!process.env.E2E_BASE_URL || !process.env.E2E_USER || !process.env.E2E_PASSWORD)) {
  throw new Error("Tryb pełny wymaga E2E_BASE_URL, E2E_USER i E2E_PASSWORD.");
}

module.exports = defineConfig({
  testDir: "./tests",
  timeout: 30000,
  retries: 0,
  workers: 1,
  reporter: [["list"], ["json", { outputFile: "results/report.json" }]],
  outputDir: "results/artifacts",
  use: {
    baseURL: process.env.E2E_BASE_URL || "http://127.0.0.1:8001",
    locale: "pl-PL",
    screenshot: "only-on-failure",
    trace: "off",
  },
});
