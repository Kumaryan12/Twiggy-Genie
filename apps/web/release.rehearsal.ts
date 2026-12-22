import { expect, test, type Page } from "@playwright/test";

const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });

async function addDosa(page: Page) {
  await page.goto("/restaurants/R001");
  await page.getByLabel("Search food").fill("Mysore Masala Dosa");
  const accepted = page.waitForResponse(
    (response) =>
      response.url().endsWith("/api/cart/items") &&
      response.request().method() === "POST",
  );
  await page
    .locator(".food")
    .filter({ has: page.getByText("Mysore Masala Dosa", { exact: true }) })
    .getByRole("button", { name: "Add", exact: true })
    .click();
  expect((await accepted).ok()).toBe(true);
  await page.goto("/genie");
  await page
    .getByLabel("Message", { exact: true })
    .fill("Review my basket for checkout");
  await button(page, "Send").click();
}

for (const width of [1440, 390]) {
  test(
    "production TLS, delivered history and approved reorder " + width,
    async ({ page }) => {
      test.setTimeout(90000);
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/genie");
      await button(page, "Start evaluation").click();
      await expect(page.getByLabel("Message", { exact: true })).toBeVisible();
      const session = (await page.context().cookies()).find(
        (cookie) => cookie.name === "twiggy_session",
      );
      expect(session?.secure).toBe(true);
      expect(session?.httpOnly).toBe(true);

      await page.goto("/settings");
      const toggle = page.getByLabel(
        "Use delivered purchases for recommendations",
      );
      await expect(toggle).not.toBeChecked();
      await toggle.click();
      await expect(toggle).toBeChecked();
      await expect(page.getByText(/Personalized ranking starts/)).toBeVisible();

      let interrupted = 0;
      await page.route(
        "**/turns/*/events?*",
        async (route) => {
          interrupted++;
          await route.abort();
        },
        { times: 1 },
      );
      for (let n = 0; n < 2; n++) {
        await addDosa(page);
        await button(page, "Approve").click();
        await page
          .getByRole("link", { name: "Track order", exact: true })
          .click();
        await expect(page.locator(".timeline")).toContainText("DELIVERED", {
          timeout: 25000,
        });
      }
      expect(interrupted).toBe(1);

      await page.goto("/genie");
      await button(page, "Recommend for me").click();
      await expect(
        page.getByText("Ordered more than once in your delivered meals").last(),
      ).toBeVisible();

      await page.goto("/settings");
      await page.getByLabel("Saved spending limit").fill("300");
      await button(page, "Save changes").click();
      await button(page, "Confirm profile update").click();
      await expect(
        page.getByText("Preferences saved. Review your basket."),
      ).toBeVisible();

      await page.goto("/genie");
      await button(page, "Reorder last delivered meal").click();
      await expect(page.locator(".turn").last()).toContainText(
        /exceeds your spending limit/,
      );
      await expect(button(page, "Approve")).toHaveCount(0);

      await page.goto("/settings");
      await page.getByLabel("Saved spending limit").fill("5000");
      await button(page, "Save changes").click();
      await button(page, "Confirm profile update").click();
      await expect(
        page.getByText("Preferences saved. Review your basket."),
      ).toBeVisible();

      await page.goto("/genie");
      await button(page, "Reorder last delivered meal").click();
      await expect(button(page, "Approve")).toBeVisible();
      await expect(
        page.getByRole("link", { name: "Track order", exact: true }),
      ).toHaveCount(0);
      await button(page, "Approve").click();
      await expect(
        page.getByRole("link", { name: "Track order", exact: true }),
      ).toBeVisible();
      await page.goto("/developers");
      await expect(page.locator("pre").first()).toContainText(
        "https://localhost:3444/mcp",
      );
    },
  );
}
