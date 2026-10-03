import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8765",
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on("error", (err) => console.error("Proxy error:", err));
        },
      },
      "/health": {
        target: "http://127.0.0.1:8765",
        changeOrigin: true,
      },
    },
  },
  build: { outDir: "dist" },
});