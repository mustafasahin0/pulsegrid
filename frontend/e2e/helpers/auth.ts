import { expect, type APIRequestContext, type Page } from "@playwright/test";

/**
 * Shared helpers for the browser E2E suite.
 *
 * Every test gets a run-unique user so specs are order-independent and
 * re-runnable against the same stack. The password is a fixed test-only
 * value (same class as scripts/e2e-smoke.sh); it is never printed.
 */

export interface TestUser {
  email: string;
  password: string;
  fullName: string;
  /** Already slug-safe: the backend derives the org slug by lower-casing
   *  and collapsing non-alphanumerics to `-`, so this is the slug. */
  orgName: string;
  orgSlug: string;
}

const TEST_PASSWORD = "Pw-E2e-Test-42!";
let counter = 0;

export function makeTestUser(slug: string): TestUser {
  counter += 1;
  const unique = `${Date.now().toString(36)}-${counter}`;
  const orgName = `pw-${slug}-${unique}`;
  return {
    email: `pw-${slug}-${unique}@example.com`,
    password: TEST_PASSWORD,
    fullName: "Playwright E2E",
    orgName,
    orgSlug: orgName,
  };
}

/** Register through the real UI; lands on /dashboard on success. */
export async function registerViaUi(page: Page, user: TestUser): Promise<void> {
  await page.goto("/register");
  await page.locator("#full_name").fill(user.fullName);
  await page.locator("#org_name").fill(user.orgName);
  await page.locator("#email").fill(user.email);
  await page.locator("#password").fill(user.password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
}

/** Log in through the real UI; lands on /dashboard on success. */
export async function loginViaUi(page: Page, user: TestUser): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password").fill(user.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
}

/**
 * Register via the API (same payload shape as scripts/e2e-smoke.sh) for
 * specs that need an authenticated session without exercising the
 * registration form. Caller then logs in through the UI.
 */
export async function seedUserViaApi(
  request: APIRequestContext,
  user: TestUser,
): Promise<void> {
  const response = await request.post("/api/v1/auth/register", {
    data: {
      email: user.email,
      password: user.password,
      full_name: user.fullName,
      org_name: user.orgName,
    },
  });
  expect(response.status(), "API registration").toBe(201);
}

/** Create a monitor via the API with the e2e-smoke payload shape. */
export async function seedMonitorViaApi(
  request: APIRequestContext,
  accessToken: string,
  name: string,
): Promise<number> {
  const response = await request.post("/api/v1/monitors", {
    headers: { Authorization: `Bearer ${accessToken}` },
    data: {
      name,
      url: "https://example.com",
      monitor_type: "http",
      interval_seconds: 60,
    },
  });
  expect(response.status(), "API monitor creation").toBe(201);
  const body = (await response.json()) as { id: number };
  return body.id;
}

/**
 * Log in via the API and return the access token, for seeding steps that
 * only need a session. Browser navigation still goes through the UI.
 */
export async function loginViaApi(
  request: APIRequestContext,
  user: TestUser,
): Promise<string> {
  const response = await request.post("/api/v1/auth/login", {
    data: { email: user.email, password: user.password },
  });
  expect(response.status(), "API login").toBe(200);
  const body = (await response.json()) as { access_token: string };
  return body.access_token;
}
