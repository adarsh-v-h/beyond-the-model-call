import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  const root = fileURLToPath(new URL("..", import.meta.url));
  const env = loadEnv(mode, root, ["BACKEND_", "FRONTEND_"]);
  const backend = `http://${env.BACKEND_HOST ?? "127.0.0.1"}:${env.BACKEND_PORT ?? "8000"}`;
  return {
    plugins: [react()],
    server: {
      host: "127.0.0.1",
      port: Number(env.FRONTEND_PORT ?? 5173),
      proxy: { "/api": backend },
    },
    test: {
      environment: "jsdom",
      include: ["tests/**/*.test.{ts,tsx}"],
      setupFiles: ["tests/setup.ts"],
      css: false,
      restoreMocks: true,
    },
  };
});
