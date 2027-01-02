import { defineConfig, devices } from "@playwright/test";

// Run inside e2e/compose.yaml, which serves the page at this address.
export default defineConfig({
  testDir: "e2e",
  forbidOnly: !!process.env.CI,
  retries: 0, // a test that only passes sometimes is a failure
  workers: 2,
  reporter: "list",
  timeout: 45_000,
  expect: { timeout: 15_000 }, // the page asks for news every two seconds
  use: {
    baseURL: process.env.SENTINEL_WEB_URL ?? "http://localhost:8080",
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
  },
});
