import { defineConfig, devices } from "@playwright/test";

/**
 * A second runner, deliberately.
 *
 * The 316 vitest tests run in jsdom, which has no layout engine: every
 * `getBoundingClientRect()` there returns zeros, so an alignment defect is
 * invisible to them and always was. Three acceptance rounds found a column
 * whose header had drifted off its own values and no test had failed.
 *
 * This config exists to run the handful of assertions that need a browser
 * that actually does layout. It is not a second unit-test suite -- if an
 * assertion does not need real geometry, it belongs in vitest.
 */
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: "http://localhost:5173",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: "npm run dev",
    url: "http://localhost:5173",
    // The dev server is usually already up while someone is working on the
    // GUI; starting a second one would only fail on the port.
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
});
