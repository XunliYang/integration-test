import { defineConfig } from '@playwright/test';

const PORTAL_URL = process.env.PORTAL_BASE_URL || process.env.PORTAL_URL || 'http://127.0.0.1:18080';

export default defineConfig({
  testDir: '.',
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }]],
  use: {
    baseURL: PORTAL_URL,
    viewport: { width: 1366, height: 768 },
    locale: 'en-US',
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    headless: true,
  },
  projects: [
    { name: 'chromium', use: { browserName: 'chromium' } },
  ],
});