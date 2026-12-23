import { defineConfig } from '@playwright/test';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const webDir = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(webDir, '../..');
const python = path.join(repoRoot, '.venv/bin/python');
const stamp = Date.now();
const authDb = path.join(os.tmpdir(), `yishan_awc-e2e-auth-${stamp}.sqlite3`);
const noAuthDb = path.join(os.tmpdir(), `yishan_awc-e2e-noauth-${stamp}.sqlite3`);
const keys = JSON.stringify({ admin: 'adm-e2e', Codex: 'codex-e2e', Gemini: 'gemini-e2e' });
const adminPassword = 'e2e-pass-123';

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [['list']],
  use: {
    baseURL: 'http://127.0.0.1:4173',
    channel: 'chrome',
    headless: true,
    viewport: { width: 1440, height: 900 },
  },
  webServer: [
    {
      command: `${python} -m uvicorn server.app.main:app --host 127.0.0.1 --port 8790`,
      cwd: repoRoot,
      env: { ...process.env, YISHAN_AWC_DB: authDb, YISHAN_AWC_KEYS: keys, YISHAN_AWC_REQUIRE_AUTH: '1', YISHAN_AWC_ADMIN_PASSWORD: adminPassword },
      url: 'http://127.0.0.1:8790/health',
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: `${python} -m uvicorn server.app.main:app --host 127.0.0.1 --port 8791`,
      cwd: repoRoot,
      env: { ...process.env, YISHAN_AWC_DB: noAuthDb, YISHAN_AWC_KEYS: keys, YISHAN_AWC_REQUIRE_AUTH: '0' },
      url: 'http://127.0.0.1:8791/health',
      reuseExistingServer: false,
      timeout: 30_000,
    },
    {
      command: 'node e2e/serve.mjs',
      cwd: webDir,
      env: { ...process.env, PORT: '4173', API_TARGET: 'http://127.0.0.1:8790' },
      url: 'http://127.0.0.1:4173',
      reuseExistingServer: false,
      timeout: 15_000,
    },
    {
      command: 'node e2e/serve.mjs',
      cwd: webDir,
      env: { ...process.env, PORT: '4174', API_TARGET: 'http://127.0.0.1:8791' },
      url: 'http://127.0.0.1:4174',
      reuseExistingServer: false,
      timeout: 15_000,
    },
  ],
});