import { test, expect } from "@playwright/test";

import {
  loginViaApi,
  loginViaUi,
  makeTestUser,
  seedMonitorViaApi,
  seedUserViaApi,
} from "./helpers/auth";

test.describe("incidents", () => {
  test("fresh user sees the empty incidents state", async ({ page, request }) => {
    const user = makeTestUser("incidents-empty");
    await seedUserViaApi(request, user);
    await loginViaUi(page, user);

    await page.goto("/dashboard/incidents");
    await expect(page.getByRole("heading", { name: "Incidents" })).toBeVisible();
    await expect(page.getByText("No incidents.")).toBeVisible();
    await expect(page.getByRole("button", { name: /Create incident/ })).toBeDisabled();
  });

  test("create an incident through the UI form", async ({ page, request }) => {
    const user = makeTestUser("incidents-create");
    await seedUserViaApi(request, user);
    const token = await loginViaApi(request, user);
    const monitorName = `pw-incident-monitor-${Date.now().toString(36)}`;
    await seedMonitorViaApi(request, token, monitorName);
    await loginViaUi(page, user);

    await page.goto("/dashboard/incidents");
    await expect(page.getByRole("heading", { name: "Incidents" })).toBeVisible();
    const createButton = page.getByRole("button", { name: /Create incident/ });
    await expect(createButton).toBeEnabled();
    await createButton.click();

    await expect(page.getByRole("heading", { name: "Create Incident" })).toBeVisible();
    await page.locator("#inc-monitor").selectOption({ label: monitorName });
    const title = `pw-incident-${Date.now().toString(36)}`;
    await page.locator("#inc-title").fill(title);
    await page.locator("#inc-severity").selectOption("minor");
    await page.getByRole("button", { name: "Open incident" }).click();

    await expect(page.getByRole("heading", { name: "Create Incident" })).toHaveCount(0);
    await expect(page.getByText(title, { exact: true }).first()).toBeVisible();
  });
});
