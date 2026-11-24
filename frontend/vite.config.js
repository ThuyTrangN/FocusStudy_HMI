import { defineConfig } from "vite";
export default defineConfig({
  server: {
    port: 8082,
    strictPort: true,
    proxy: {
      "/api": {
        target: process.env.FOCUSSTUDY_API_PROXY || "http://127.0.0.1:8000",
        ws: true,
      },
    },
  },
});
