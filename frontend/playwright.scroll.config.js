import { defineConfig } from "@playwright/test";
import path from "node:path";
export default defineConfig({
  testDir:"./tests", testMatch:"pdf-scroll.scroll.js", workers:1, timeout:60000,
  outputDir:"../data/pdf-scroll-tests/artifacts", reporter:"list",
  use:{ baseURL:"http://127.0.0.1:8093", channel:"msedge", headless:true, screenshot:"only-on-failure", trace:"retain-on-failure" },
  webServer:[
    { command:`"${path.resolve("../.venv/Scripts/python.exe")}" tests/start_pdf_scroll_backend.py`, url:"http://127.0.0.1:8011/api/v1/health", reuseExistingServer:false },
    { command:"npm run dev -- --host 127.0.0.1 --port 8093", url:"http://127.0.0.1:8093", env:{ FOCUSSTUDY_API_PROXY:"http://127.0.0.1:8011" }, reuseExistingServer:false },
  ],
});
