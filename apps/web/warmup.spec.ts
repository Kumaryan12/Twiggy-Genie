import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("warm-up retries unready responses and opens the original deep link", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "dark", reducedMotion: "reduce" });
  await page.setViewportSize({ width: 320, height: 568 });
  let probes = 0;
  let ready = false;
  let authRequests = 0;
  await page.route("**/ready", (route) => {
    probes++;
    return route.fulfill({
      status: probes === 1 ? 503 : 200,
      json: { status: ready ? "ready" : "unready" },
    });
  });
  await page.route("**/api/auth/me", (route) => {
    authRequests++;
    return route.fulfill({ status: 401, json: { error: { code: "expired" } } });
  });

  await page.goto("/orders?from=demo");
  await expect(page.getByRole("status")).toHaveText("Warming up the kitchen…");
  await expect(page.getByText(/backend runs on Render/)).toBeVisible();
  await page.getByRole("button", { name: "Next feature" }).click();
  await expect(page.getByText("Set your food rules")).toBeVisible();
  await page.getByRole("button", { name: "Previous feature" }).click();
  await expect(page.getByText("Order in your own words")).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Twiggy Genie" }),
  ).toBeVisible();
  await expect(page.getByRole("link", { name: "GitHub" })).toHaveCount(0);
  await expect(page.locator("dd")).toHaveText(["120", "3,000", "16"]);
  expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
  expect(await page.evaluate(() => document.body.scrollWidth)).toBe(320);
  const scan = await new AxeBuilder({ page }).analyze();
  expect(scan.violations.map((v) => v.id)).toEqual([]);
  await expect.poll(() => probes).toBeGreaterThanOrEqual(2);
  await expect(page.getByRole("timer")).toHaveText(/^[1-9]\d*s elapsed$/);
  expect(authRequests).toBe(0);
  ready = true;
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
  await expect(page).toHaveURL(/\/orders\?from=demo$/);
  expect(authRequests).toBe(1);
});

test("a ready backend releases the page without a minimum splash duration", async ({
  page,
}) => {
  await page.clock.install();
  await page.clock.pauseAt(new Date(Date.now() + 1000));
  await page.route("**/ready", (route) =>
    route.fulfill({ json: { status: "ready" } }),
  );
  await page.goto("/developers");
  await expect(
    page.getByRole("heading", { name: "Connect to Twiggy Genie" }),
  ).toBeVisible();
});
