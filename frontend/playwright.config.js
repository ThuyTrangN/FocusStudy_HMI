import { defineConfig } from "@playwright/test";
import path from "node:path";
const python = path.resolve("../.venv/Scripts/python.exe");
export default defineConfig({
  testDir: "./tests",
  testMatch: "*.spec.js",
  workers: 1,
  timeout: 90000,
  reporter: [
    ["list"],
    ["json", { outputFile: "../data/study-flow-tests/browser-results.json" }],
  ],
  outputDir: "../data/study-flow-tests/artifacts",
  use: {
    baseURL: "http://127.0.0.1:8083",
    channel: "msedge",
    headless: true,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command: `"${python}" tests/start_backend.py`,
      url: "http://127.0.0.1:8001/api/v1/health",
      reuseExistingServer: false,
      timeout: 60000,
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 8083",
      url: "http://127.0.0.1:8083",
      env: { FOCUSSTUDY_API_PROXY: "http://127.0.0.1:8001" },
      reuseExistingServer: false,
      timeout: 60000,
    },
  ],
});
