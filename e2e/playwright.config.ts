import { defineConfig, devices } from "@playwright/test";
import os from "node:os";
import path from "node:path";

// Unusual ports so the tests never collide with a dev server the developer already has running.
const API_PORT = 8765;
const WEB_PORT = 3765;
const API_BASE = `http://127.0.0.1:${API_PORT}/api/v1`;
const WEB_ORIGIN = `http://127.0.0.1:${WEB_PORT}`;
// A fresh database file per run, outside the repository.
const DATABASE_FILE = path.join(os.tmpdir(), `skillbridge-e2e-${process.pid}.db`);

export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"]],
  use: {
    baseURL: WEB_ORIGIN,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "phone", use: { ...devices["Pixel 7"] } },
  ],
  webServer: [
    {
      // The real API, on SQLite, migrated through Alembic exactly as a normal run would.
      command: `uv run --project ../backend uvicorn app.main:app --app-dir ../backend --host 127.0.0.1 --port ${API_PORT}`,
      url: `${API_BASE}/ready`,
      env: { DATABASE_URL: `sqlite:///${DATABASE_FILE}`, CORS_ORIGINS: WEB_ORIGIN, LOG_LEVEL: "INFO" },
      timeout: 60_000,
      reuseExistingServer: false,
    },
    {
      // The production build, with the API address baked in (NEXT_PUBLIC_* is build-time).
      command: `npm --prefix ../frontend run build && npm --prefix ../frontend run start -- --hostname 127.0.0.1 --port ${WEB_PORT}`,
      url: WEB_ORIGIN,
      env: { NEXT_PUBLIC_API_BASE: API_BASE, NEXT_TELEMETRY_DISABLED: "1" },
      timeout: 240_000,
      reuseExistingServer: false,
    },
  ],
});
