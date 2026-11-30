import { defineConfig } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { browser } from './playwright.config.js';

const python = process.env.BANKSAATHI_PYTHON || 'python';
const backend = fileURLToPath(new URL('../backend/', import.meta.url));
const selectedOrigin = process.env.BANKSAATHI_E2E_ORIGIN;

export default defineConfig({
  testDir: './tests/integration',
  outputDir: './test-results/integration',
  workers: 1,
  use: { ...browser, baseURL: selectedOrigin || 'http://127.0.0.1:4174' },
  webServer: selectedOrigin ? undefined : [
    {
      command: `"${python}" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log`,
      cwd: backend,
      url: 'http://127.0.0.1:8000/api/health',
      env: {
        DATABASE_PATH: join(tmpdir(), `banksaathi-browser-${randomUUID()}.sqlite3`),
        ALLOWED_HOSTS: '["127.0.0.1","localhost","backend"]',
        AZURE_SPEECH_KEY: '', AZURE_SPEECH_RESOURCE: '', GEMINI_API_KEY: '', GEMINI_MODEL: '', SPEECH_API_KEY: '',
      },
    },
    {
      command: 'npm run preview -- --host 127.0.0.1 --port 4174 --strictPort',
      url: 'http://127.0.0.1:4174',
    },
  ],
});
