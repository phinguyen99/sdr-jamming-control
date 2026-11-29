import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import path from "node:path";

// Build ra thang thu muc tinh cua backend (FastAPI mount StaticFiles tai "/"):
// dich vu Windows chi phuc vu file da build, KHONG can Node luc chay.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: path.resolve(__dirname, "../backend/app/static"),
    emptyOutDir: true,
  },
  server: {
    port: 5175,
    host: "0.0.0.0",
    proxy: {
      // KHONG bat changeOrigin: backend chong CSRF bang cach so hostname cua Origin voi Host,
      // giu nguyen Host cua trinh duyet (localhost:5175) thi hai ben khop.
      "/api": { target: "http://127.0.0.1:8003" },
    },
  },
  test: { environment: "node", include: ["src/**/*.test.ts"] },
});
