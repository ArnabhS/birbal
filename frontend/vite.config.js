import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const page = (name) => fileURLToPath(new URL(name, import.meta.url));

// `npm run dev` serves the UI on :5173 and forwards the API and WebSocket to the
// FastAPI app on :3000 (docker compose up). Production: FastAPI serves dist/.
// Three pages: the app (index.html), the other side's signing page (sign.html, served by
// FastAPI at /sign/<token>) and the agreement (agreement.html, at /agreement/<share token>).
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: false,
    rollupOptions: {
      input: { index: page("index.html"), sign: page("sign.html"), agreement: page("agreement.html") },
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:3000",
      "/ws": { target: "ws://localhost:3000", ws: true },
    },
  },
});
