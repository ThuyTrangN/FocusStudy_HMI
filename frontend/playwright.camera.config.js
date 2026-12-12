import base from "./playwright.scroll.config.js";
export default { ...base, timeout: 30000, testMatch: ["image04.camera.js", "image04.integration.js", "webcam.spec.js", "image03.documents.js", "pdf-scroll.scroll.js"], outputDir: "../data/ui-v4-image04/artifacts" };
