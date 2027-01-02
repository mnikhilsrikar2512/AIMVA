import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";
import { firstLoad } from "./scripts/first-load.mjs";

export default defineConfig({
  plugins: [react(), tailwindcss(), firstLoad()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
  // Pre-bundle lazily loaded libraries up front so Vite never re-optimises (and duplicates React) mid-session.
  optimizeDeps: { include: ["three", "@react-three/fiber", "framer-motion"] },
  // Production bundle: minified, and never with source maps (they would hand out the readable source).
  build: { sourcemap: false, minify: true },
  server: {
    port: 5173,
    proxy: {
      "/api": { target: "http://localhost:8000", ws: true },  // ws: live call listening (/api/public/voice/live)
      "/s/": "http://localhost:8000",
    },
  },
});
