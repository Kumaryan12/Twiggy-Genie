import { expect, test, type Page } from "@playwright/test";
import { mkdir } from "node:fs/promises";

test.skip(
  process.env.TWIGGY_PREFERENCES !== "1",
  "Needs the accelerated seeded loopback simulation",
);

const button = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });

async function send(page: Page, text: string) {
  await page.getByLabel("Message", { exact: true }).fill(text);
  await button(page, "Send").click();
}

for (const width of [1440, 390]) {
  test(
    "delivered-history suggestions and approved reorder " + width,
    async ({ page }) => {
      test.setTimeout(120000);
      await page.setViewportSize({ width, height: 930 });
      await page.goto("/genie");
      await button(page, "Start evaluation").click();
      await expect(page.getByLabel("Message", { exact: true })).toBeVisible();
      await page.goto("/settings");
      const enabled = page.getByRole("checkbox", {
        name: "Use delivered purchases for recommendations",
      });
      await expect(enabled).not.toBeChecked();
      await enabled.click();
      await expect(page.getByText(/Personalized ranking starts/)).toBeVisible();
      await page.goto("/genie");
      await button(page, "Recommend for me").click();
      await expect(page.locator(".turn .food").first()).toBeVisible();
      await expect(
        page.getByText("Ordered more than once in your delivered meals"),
      ).toHaveCount(0);

      for (let n = 0; n < 2; n++) {
        await send(page, "/add D0001");
        await expect(
          page.getByText(/1 × Mysore Masala Dosa/).last(),
        ).toBeVisible();
        await send(page, "/preview");
        await button(page, "Approve").click();
        await page
          .getByRole("link", { name: "Track order", exact: true })
          .click();
        await expect(page.locator(".timeline")).toContainText("DELIVERED", {
          timeout: 30000,
        });
        await page.goto("/genie");
      }
      await button(page, "Recommend for me").click();
      const explained = page
        .getByText("Ordered more than once in your delivered meals")
        .last();
      await expect(explained).toBeVisible();
      await explained.scrollIntoViewIfNeeded();
      if (process.env.TWIGGY_CAPTURE === "1") {
        const folder = "../../docs/screenshots/preferences";
        await mkdir(folder, { recursive: true });
        await page.screenshot({
          path: folder + "/recommendation-" + width + ".png",
          animations: "disabled",
        });
      }

      for (const limit of ["300", "5000"]) {
        await page.goto("/settings");
        await page.getByLabel("Saved spending limit").fill(limit);
        await button(page, "Save changes").click();
        await button(page, "Confirm profile update").click();
        await expect(
          page.getByText("Preferences saved. Review your basket."),
        ).toBeVisible();
        await page.goto("/genie");
        if (limit === "300") {
          await button(page, "Recommend for me").click();
          await expect(
            page.locator(".turn").last().locator(".food").first(),
          ).toBeVisible();
          await expect(
            page
              .locator(".turn")
              .last()
              .getByText("Mysore Masala Dosa", { exact: true }),
          ).toHaveCount(0);
        }
      }
      await button(page, "Reorder last delivered meal").click();
      await expect(button(page, "Approve")).toBeVisible();
      await expect(
        page.getByText(/latest delivered meal to the basket/).last(),
      ).toBeVisible();
      await expect(
        page.getByRole("link", { name: "Track order", exact: true }),
      ).toHaveCount(0);
      await button(page, "Approve").click();
      await expect(
        page.getByRole("link", { name: "Track order", exact: true }),
      ).toBeVisible();

      await page.goto("/settings");
      await expect(enabled).toBeChecked();
      await enabled.click();
      await expect(enabled).not.toBeChecked();
      await page.reload();
      await expect(enabled).not.toBeChecked();
      await page.goto("/genie");
      await expect(page.locator(".turn .food").first()).toBeVisible();
      await expect(
        page.getByText("Ordered more than once in your delivered meals"),
      ).toHaveCount(0);
      await page.goto("/explore");
      await page.getByLabel("Sort").selectOption("for-you");
      await expect(page.locator(".food").first()).toBeVisible();
      await expect(
        page.getByText("Ordered more than once in your delivered meals"),
      ).toHaveCount(0);
    },
  );
}
