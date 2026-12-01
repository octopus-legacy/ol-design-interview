import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// make dev sets both ports. The defaults here match the Makefile.
const webPort = Number(process.env.WEB_PORT || 5173);
const apiPort = Number(process.env.API_PORT || 8000);

export default defineConfig({
  plugins: [react()],
  server: {
    port: webPort,
    // Stop if the port is taken. The app should never start on a different port without saying so.
    strictPort: true,
    // Keeps the browser on one origin, so there is no CORS to think about.
    proxy: {
      "/api": {
        target: `http://127.0.0.1:${apiPort}`,
        changeOrigin: true,
      },
    },
  },
});
