import { defineConfig, devices } from "@playwright/test";

/** The new-hire portal against the compose stack, phone first. */
const launchOptions = process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {};

export default defineConfig({
  testDir: "./e2e",
  retries: process.env.CI ? 2 : 0,
  reporter: [["html", { open: "never" }], ["list"]],
  use: {
    baseURL: process.env.PORTAL_URL ?? "http://localhost:3002/welcome/",
    locale: "fa-IR",
    timezoneId: "Asia/Tehran",
    trace: "retain-on-failure",
    launchOptions,
  },
  projects: [
    { name: "mobile-fa", testIgnore: /demo\.spec\.ts/, use: { ...devices["Pixel 7"] } },
    {
      name: "demo",
      testMatch: /demo\.spec\.ts/,
      use: { ...devices["Pixel 7"], video: { mode: "on", size: { width: 412, height: 915 } } },
    },
  ],
});
