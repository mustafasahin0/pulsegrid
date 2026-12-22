import { test, expect } from "@playwright/test";

import {
  loginViaUi,
  makeTestUser,
  seedUserViaApi,
} from "./helpers/auth";

test.describe("monitors", () => {
  test("create a monitor through the Add Monitor modal", async ({
    page,
    request,
  }) => {
    const user = makeTestUser("monitors-create");
    await seedUserViaApi(request, user);
    await loginViaUi(page, user);

    const monitorName = `pw-monitor-${Date.now().toString(36)}`;
    await page.getByRole("button", { name: /Add Monitor/ }).first().click();
    await expect(page.getByRole("heading", { name: "Add Monitor" })).toBeVisible();
    await page.locator("#m-name").fill(monitorName);
    await page.locator("#m-url").fill("https://example.com");
    await page.getByRole("button", { name: "Create monitor" }).click();

    await expect(page.getByText(monitorName, { exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Add Monitor" })).toHaveCount(0);
  });

  test("submitting the Add Monitor form empty keeps the modal open", async ({
    page,
    request,
  }) => {
    const user = makeTestUser("monitors-validation");
    await seedUserViaApi(request, user);
    await loginViaUi(page, user);

    await page.getByRole("button", { name: /Add Monitor/ }).first().click();
    await expect(page.getByRole("heading", { name: "Add Monitor" })).toBeVisible();
    // #m-name and #m-url are HTML `required`, so the native validation
    // blocks submission and the modal stays open.
    await page.getByRole("button", { name: "Create monitor" }).click();
    await expect(page.getByRole("heading", { name: "Add Monitor" })).toBeVisible();
    await expect(page.locator("#m-name")).toBeVisible();
    await expect(page.locator("#m-url")).toBeVisible();
  });
});
