import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  retries: 0,
  timeout: 120000,
  expect: { timeout: 8000 },
  use: {
    actionTimeout: 10000,
    baseURL: process.env.APP_ORIGIN,
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
    viewport: { width: 1440, height: 900 },
  },
  reporter: "list",
});
