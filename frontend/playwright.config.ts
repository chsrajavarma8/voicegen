import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig } from "@playwright/test";

// Prefer the project venv (Python 3.12) over whatever `python` is on PATH.
const PY = existsSync("../.venv/Scripts/python.exe")
  ? `"${resolve("../.venv/Scripts/python.exe")}"`
  : existsSync("../.venv/bin/python")
    ? "../.venv/bin/python"
    : "python";

const PORT = Number(process.env.VOICEGEN_E2E_PORT ?? 8799);
// Uses the installed Google Chrome (no browser download). Set VOICEGEN_E2E_BROWSER=chromium to use
// Playwright's bundled Chromium instead (after `npx playwright install chromium`).
const channel = process.env.VOICEGEN_E2E_BROWSER === "chromium" ? undefined : "chrome";

export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  retries: 0,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: `http://127.0.0.1:${PORT}`, channel, acceptDownloads: true, trace: "retain-on-failure" },
  webServer: {
    command: `${PY} ../tests/e2e_server.py --port ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/health`,
    timeout: 120_000,
    reuseExistingServer: false,
    env: { VOICEGEN_WEB_MODE: "false", PYTHONUTF8: "1" },
  },
});
