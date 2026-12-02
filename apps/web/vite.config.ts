import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
// In dev, /api/* is proxied to the FastAPI backend so no CORS setup is needed.
export default defineConfig({
  plugins: [react()],
  server: { host: true, proxy: { "/api": { target: "http://localhost:8000", rewrite: (p) => p.replace(/^\/api/, "") } } },
});
