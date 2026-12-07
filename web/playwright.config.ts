import { defineConfig } from '@playwright/test';

const apiPort = Number(process.env.FLEET_TEST_API_PORT ?? 8000);
const webPort = Number(process.env.FLEET_TEST_WEB_PORT ?? 5173);
const apiURL = `http://127.0.0.1:${apiPort}`;
const webURL = `http://127.0.0.1:${webPort}`;

export default defineConfig({
  testDir: './tests',
  workers: 1,
  use: { baseURL: webURL, browserName: 'webkit', viewport: { width: 1080, height: 760 } },
  webServer: [
    {
      command: `cd ../backend && uv run --locked uvicorn fleet_release.api:app --host 127.0.0.1 --port ${apiPort}`,
      env: { FLEET_DB: `/tmp/fleet-playwright-${process.pid}.sqlite3` },
      url: `${apiURL}/api/health`,
    },
    { command: `npm run dev -- --strictPort --port ${webPort}`, url: webURL, env: { FLEET_API_URL: apiURL } },
  ],
});
