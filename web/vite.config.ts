import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "path";

// start.sh exporta LS_API_URL con el puerto real de la API en Docker.
const apiTarget = process.env.LS_API_URL || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
  server: {
    strictPort: true,
    proxy: {
      "/api": {
        target: apiTarget,
        ws: true,
      },
    },
  },
});
