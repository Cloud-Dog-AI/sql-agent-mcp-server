import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  forbidOnly: true,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  testDir: '.',
  testMatch: ['*.spec.ts'],
  timeout: 600_000,
  reporter: [
    ['list'],
    ['junit', { outputFile: process.env.PLAYWRIGHT_JUNIT_OUTPUT ?? 'junit.xml' }],
    ['html', { outputFolder: process.env.PLAYWRIGHT_HTML_OUTPUT ?? 'playwright-report', open: 'never' }],
  ],
  outputDir: process.env.PLAYWRIGHT_TEST_RESULTS ?? 'test-results',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:8041',
    trace: 'on',
    screenshot: 'on',
    video: 'off',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
