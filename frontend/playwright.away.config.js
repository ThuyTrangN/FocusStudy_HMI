import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests", testMatch: "away-reminder.spec.js", workers: 1,
  timeout: 30000, reporter: "list", outputDir: "../data/away-reminder-tests/artifacts",
  use: { baseURL: "http://127.0.0.1:8097", channel: "msedge", headless: true },
  webServer: { command: "npm run dev -- --host 127.0.0.1 --port 8097", url: "http://127.0.0.1:8097", reuseExistingServer: false },
});
