import { test, expect } from "@playwright/test";

import {
  loginViaUi,
  makeTestUser,
  registerViaUi,
  seedUserViaApi,
} from "./helpers/auth";

test.describe("auth", () => {
  test("register via UI lands on the dashboard", async ({ page }) => {
    const user = makeTestUser("auth-register");
    await registerViaUi(page, user);
    // The dashboard loads its data without an error banner.
    await expect(page.locator("p.text-rose-400")).toHaveCount(0);
  });

  test("login via UI after API seeding lands on the dashboard", async ({
    page,
    request,
  }) => {
    const user = makeTestUser("auth-login");
    await seedUserViaApi(request, user);
    await loginViaUi(page, user);
  });

  test("wrong password stays on /login with an error", async ({
    page,
    request,
  }) => {
    const user = makeTestUser("auth-wrong-password");
    await seedUserViaApi(request, user);
    await page.goto("/login");
    await page.getByLabel("Email").fill(user.email);
    await page.getByLabel("Password").fill("Wrong-Password-99!");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.locator("p.text-rose-400")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Dashboard" })).toHaveCount(
      0,
    );
  });

  test("unauthenticated /dashboard redirects to /login", async ({ page }) => {
    // The guard lives in dashboard/layout.tsx: bootstrapSession reports
    // "signed-out" and the layout replaces the route with /login.
    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  });
});
