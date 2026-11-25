import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// `npm run dev` serves the console on :5174 and forwards API calls to the backend
// (http://localhost:8000, or VITE_API_PROXY from .env.development.local).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  return {
    plugins: [react()],
    server: { port: 5174, strictPort: true, proxy: { "/api": env.VITE_API_PROXY || "http://localhost:8000" } },
    build: { outDir: "dist", emptyOutDir: true, sourcemap: false },
  };
});
