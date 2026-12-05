import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  workers: 1,
  use: { baseURL: 'http://127.0.0.1:5173', browserName: 'webkit', viewport: { width: 1080, height: 760 } },
  webServer: [
    {
      command: 'cd ../backend && uv run uvicorn fleet_release.api:app --host 127.0.0.1 --port 8000',
      env: { FLEET_DB: `/tmp/fleet-playwright-${process.pid}.sqlite3` },
      url: 'http://127.0.0.1:8000/api/health',
    },
    { command: 'npm run dev -- --strictPort', url: 'http://127.0.0.1:5173' },
  ],
});
