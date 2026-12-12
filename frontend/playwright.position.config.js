import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests", testMatch: "reading-position.position.js", workers: 1, timeout: 90000,
  reporter: "list", outputDir: process.env.FOCUSSTUDY_POSITION_ARTIFACTS || "../data/reading-position-tests",
  use: { baseURL: process.env.FOCUSSTUDY_POSITION_BASE_URL || "http://127.0.0.1:8085",
    channel: "msedge", headless: true, viewport: { width: 1440, height: 1000 },
    trace: "retain-on-failure", screenshot: "only-on-failure" },
});
