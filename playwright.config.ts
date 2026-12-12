import { defineConfig, devices } from '@playwright/test';

const apiPort = 8000;
const appPort = 3000;

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL: `http://127.0.0.1:${appPort}`,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: 'cd backend && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000',
      url: `http://127.0.0.1:${apiPort}/api/health`,
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
      env: { VILLIAN_HOME: process.env.VILLIAN_E2E_HOME || '/tmp/villian-e2e-projects' },
    },
    {
      command: 'npm run dev -- --hostname 127.0.0.1 --port 3000',
      env: { NEXT_PUBLIC_VILLIAN_API: 'http://127.0.0.1:8000' },
      url: `http://127.0.0.1:${appPort}`,
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
  ],
});
