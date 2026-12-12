import path from "node:path";
import base from "./playwright.scroll.config.js";
export default {...base, testMatch:["image05.history.js","pdf-scroll.scroll.js","webcam.spec.js","image04.integration.js"], outputDir:"../data/ui-v5-image05/artifacts",webServer:[{...base.webServer[0],command:`"${path.resolve("../.venv/Scripts/python.exe")}" tests/start_history_backend.py`},base.webServer[1]]};
