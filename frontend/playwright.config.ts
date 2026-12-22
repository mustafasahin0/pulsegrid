import { defineConfig, devices } from "@playwright/test";

/**
 * Browser E2E for the PulseGrid frontend.
 *
 * Run through an isolated stack via:
 *   bash scripts/e2e-frontend.sh <slug>
 * which builds, migrates, and starts its own Compose project and then
 * invokes `npm run test:e2e` with PLAYWRIGHT_BASE_URL pointed at that
 * stack's nginx host port. Do NOT run against the default `pulsegrid`
 * project or a developer's running stack.
 *
 * PLAYWRIGHT_BASE_URL must be the nginx entrypoint: the app calls the
 * API via the relative `/api/v1` base, proxied by nginx. There is
 * intentionally no `webServer` block — a `next dev` server would have
 * no backend behind the relative API path.
 *
 * Host-only browser install (never in the frontend Docker image):
 *   cd frontend && npx playwright install chromium          (macOS)
 *   cd frontend && npx playwright install --with-deps chromium (Linux)
 */

// Fail fast: a missing base URL would otherwise run against the wrong
// origin (or fail with a misleading navigation error mid-suite).
const baseURL = process.env.PLAYWRIGHT_BASE_URL;
if (!baseURL) {
  throw new Error(
    "PLAYWRIGHT_BASE_URL is not set. Run the suite via " +
      "scripts/e2e-frontend.sh, which points it at an isolated stack's " +
      "nginx port.",
  );
}

export default defineConfig({
  testDir: "./e2e",
  timeout: 30_000,
  expect: {
    timeout: 5_000,
  },
  // Serial: the auth rate limiter and shared backend make parallel
  // registration/login flows flaky. Each test still uses a unique user.
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
