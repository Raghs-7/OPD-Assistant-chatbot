import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 40_000,
  use: {
    baseURL: process.env.OPD_TEST_URL || "http://127.0.0.1:8080",
    launchOptions: { executablePath: process.env.CHROME_BIN },
  },
});
