import { test, expect } from "@playwright/test";
import { mockReadiness } from "./mock-readiness";

for (const width of [375, 1280]) {
  test(`preview at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await mockReadiness(page);
    await page.route("**/api/v1/health", (route) =>
      route.fulfill({ json: { status: "ok" } }),
    );
    await page.goto("/");
    await expect(page.getByRole("status")).toHaveText("API online");
    await expect(page.getByText(/Ordering is unavailable/)).toBeVisible();
    expect(
      await page.evaluate(() => document.body.scrollWidth),
    ).toBeLessThanOrEqual(width);
  });
}
