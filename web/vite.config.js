import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// M2C runs on its own ports so it can sit next to the Asset Ops demo (8000/5180)
const uiPort = Number(process.env.UI_PORT || 5190);
const apiPort = Number(process.env.API_PORT || 8010);

export default defineConfig({
  plugins: [react()],
  server: { port: uiPort, strictPort: true, proxy: { "/api": `http://127.0.0.1:${apiPort}` } },
});
