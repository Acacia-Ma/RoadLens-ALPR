import { defineConfig } from '@playwright/test';
const port = Number(process.env.ROADLENS_TEST_PORT || 15026);
export default defineConfig({
  testDir: './tests',
  globalSetup: './tests/start-server.ts',
  workers: 1,
  reporter: 'list',
  preserveOutput: 'failures-only',
  timeout: 120000,
  expect: { timeout: 20000 },
  use: {
    baseURL: 'http://127.0.0.1:' + port,
    locale: 'zh-CN',
    viewport: { width: 1440, height: 900 },
    channel: process.env.PLAYWRIGHT_CHANNEL || (process.platform === 'win32' ? 'msedge' : undefined),
    launchOptions: { args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] },
    screenshot: 'only-on-failure',
  },
});
