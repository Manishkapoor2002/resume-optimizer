import path from "path";
import { defineConfig } from "@playwright/test";

const repoRoot = path.resolve(__dirname, "../..");

export default defineConfig({
  testDir: __dirname,
  testMatch: "*.spec.ts",
  timeout: 90_000,
  expect: {
    timeout: 15_000,
  },
  fullyParallel: false,
  retries: 0,
  use: {
    baseURL: "http://127.0.0.1:5174",
    channel: "chrome",
    headless: true,
    acceptDownloads: true,
    trace: "on-first-retry",
  },
  webServer: [
    {
      command: `${repoRoot}/backend/.venv/bin/python ${repoRoot}/tests/e2e/e2e_backend.py`,
      url: "http://127.0.0.1:8011/api/v1/health",
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: `VITE_API_PROXY_TARGET=http://127.0.0.1:8011 npm run dev -- --port 5174 --strictPort`,
      cwd: `${repoRoot}/frontend`,
      url: "http://127.0.0.1:5174",
      reuseExistingServer: false,
      timeout: 30_000,
    },
  ],
});
