import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The FastAPI backend serves the /v1 contract on :8000. Proxy it so the SPA talks to a
// single origin in dev (no CORS) — the same path nginx proxies to in infra/nginx.conf.
export default defineConfig({
  plugins: [react()],
  server: {
    // Bind to 0.0.0.0 so other devices on the LAN can reach the dev server by IP.
    host: true,
    port: 5173,
    // Vite guards against DNS-rebinding by only serving known hosts; allow any host on
    // the trusted local network (e.g. http://192.168.100.6:5173).
    allowedHosts: true,
    proxy: {
      "/v1": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: true,
  },
});
