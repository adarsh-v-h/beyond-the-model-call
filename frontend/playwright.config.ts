import { defineConfig } from "@playwright/test";

const BACKEND_PORT = "8100";
const FRONTEND_PORT = "5273";
const url = `http://127.0.0.1:${FRONTEND_PORT}`;

export default defineConfig({
  testDir: "tests/browser",
  workers: 1,
  reporter: "list",
  use: {
    baseURL: url,
    channel: "chrome",
    viewport: { width: 1280, height: 800 },
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: `.venv/bin/python -m uvicorn tests.browser_app:build --factory --host 127.0.0.1 --port ${BACKEND_PORT}`,
      cwd: "../backend",
      url: `http://127.0.0.1:${BACKEND_PORT}/api/options`,
      reuseExistingServer: false,
    },
    {
      command: "npx vite --strictPort",
      url,
      env: { BACKEND_HOST: "127.0.0.1", BACKEND_PORT, FRONTEND_PORT },
      reuseExistingServer: false,
    },
  ],
});
