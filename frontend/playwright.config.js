import { defineConfig } from '@playwright/test';

export const browser = {
  browserName: 'chromium',
  launchOptions: {
    executablePath: process.env.BANKSAATHI_CHROME || undefined,
    args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'],
  },
};

export default defineConfig({
  testDir: './tests/browser',
  outputDir: './test-results/browser',
  workers: 2,
  use: { ...browser, baseURL: 'http://127.0.0.1:4173' },
  webServer: {
    command: 'npm run dev -- --host 127.0.0.1 --port 4173 --strictPort',
    url: 'http://127.0.0.1:4173',
  },
});
