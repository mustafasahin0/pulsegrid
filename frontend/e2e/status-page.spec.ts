import { test, expect } from "@playwright/test";

import { makeTestUser, seedUserViaApi } from "./helpers/auth";

/**
 * The public status page is keyed by org slug (GET /status/{slug}), which
 * the backend derives from the registration org_name. Seeding via the API
 * with a slug-safe org name makes the public URL predictable; the browser
 * then visits it unauthenticated.
 */
test.describe("public status page", () => {
  test("seeded org renders the operational banner without login", async ({
    page,
    request,
  }) => {
    const user = makeTestUser("status-page");
    await seedUserViaApi(request, user);

    await page.goto(`/status/${user.orgSlug}`);
    await expect(page.getByRole("heading", { name: user.orgName })).toBeVisible();
    await expect(page.getByText("All systems operational")).toBeVisible();
    await expect(page).toHaveURL(`/status/${user.orgSlug}`);
  });

  test("subscribe form renders on a public status page", async ({
    page,
    request,
  }) => {
    const user = makeTestUser("status-subscribe");
    await seedUserViaApi(request, user);

    await page.goto(`/status/${user.orgSlug}`);
    await expect(
      page.getByRole("heading", { name: "Subscribe to updates" }),
    ).toBeVisible();
    await expect(page.locator('input[type="email"]')).toBeVisible();
    await expect(page.getByRole("button", { name: "Subscribe" })).toBeVisible();
  });

  test("unknown slug renders the unavailable state without crashing", async ({
    page,
  }) => {
    const slug = `pw-missing-${Date.now().toString(36)}`;
    await page.goto(`/status/${slug}`);
    await expect(page.getByText("Status page unavailable")).toBeVisible();
    await expect(page).toHaveURL(`/status/${slug}`);
  });
});
