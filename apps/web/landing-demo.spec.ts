import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { mockReadiness } from "./mock-readiness";

const viewports = [
  { width: 320, height: 740 },
  { width: 375, height: 812 },
  { width: 390, height: 844 },
  { width: 768, height: 900 },
  { width: 1024, height: 768 },
  { width: 1440, height: 900 },
];

for (const colorScheme of ["light", "dark"] as const) {
  test(`interactive walkthrough states, keyboard, budget and axe (${colorScheme})`, async ({
    page,
  }) => {
    const errors: string[] = [];
    const apiWrites: string[] = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (m) => {
      if (m.type() === "error") errors.push(m.text());
    });
    page.on("request", (req) => {
      if (req.url().includes("/api/") && req.method() !== "GET") {
        apiWrites.push(`${req.method()} ${req.url()}`);
      }
    });
    await page.emulateMedia({ colorScheme });
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockReadiness(page);
    await page.route("**/api/v1/health", (r) =>
      r.fulfill({ json: { status: "ok" } }),
    );
    await page.goto("/");
    await expect(page.getByRole("status")).toHaveText("API online");

    // State 01 — The request
    const tabRequest = page.getByRole("tab", { name: /The request/ });
    const tabDishes = page.getByRole("tab", { name: /Eligible dishes/ });
    const tabReview = page.getByRole("tab", { name: /Basket review/ });

    await expect(tabRequest).toHaveAttribute("aria-selected", "true");
    await expect(
      page.getByText(/Kuch light vegetarian dinner dikhao/),
    ).toBeVisible();
    await expect(page.getByText(/Illustrative sample/i).first()).toBeVisible();

    const scan = async () => {
      const report = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
        .analyze();
      expect(
        report.violations.map((v) => [v.id, v.nodes.map((n) => n.target)]),
      ).toEqual([]);
    };

    await scan();

    // Keyboard tab navigation (ArrowRight -> State 02, ArrowRight -> State 03, Home -> State 01, End -> State 03)
    await tabRequest.focus();
    await page.keyboard.press("ArrowRight");
    await expect(tabDishes).toHaveAttribute("aria-selected", "true");
    await expect(page.getByText("Allergen details unknown")).toBeVisible();
    await expect(page.getByText("Check allergens")).toBeVisible();
    await scan();

    await page.keyboard.press("End");
    await expect(tabReview).toHaveAttribute("aria-selected", "true");
    await expect(page.getByText("₹275.00")).toBeVisible();
    await expect(page.getByText("₹25.00 remaining before cap")).toBeVisible();
    await scan();

    // Push basket over ₹300 limit and confirm approval disables
    await page
      .getByRole("button", { name: "Increase Steamed Idli & Sambar" })
      .click();
    await expect(page.getByText("₹395.00")).toBeVisible();
    await expect(page.getByText(/over your ₹300\.00 session limit/)).toBeVisible();
    await expect(
      page.getByRole("button", { name: /Approve \(demo\)/ }),
    ).toBeDisabled();

    // Return within cap and verify demo-only decision feedback
    await page
      .getByRole("button", { name: "Decrease Steamed Idli & Sambar" })
      .click();
    await page.getByRole("button", { name: "Reject", exact: true }).click();
    await expect(page.getByText(/Preview rejected/)).toBeVisible();
    await page.getByRole("button", { name: /Approve \(demo\)/ }).click();
    await expect(page.getByText(/Preview only — no order was placed/)).toBeVisible();

    // Keyboard Home & ArrowLeft wrap
    await tabReview.focus();
    await page.keyboard.press("Home");
    await expect(tabRequest).toHaveAttribute("aria-selected", "true");
    await page.keyboard.press("ArrowLeft");
    await expect(tabReview).toHaveAttribute("aria-selected", "true");

    // Zero backend mutations and zero runtime/console errors
    expect(apiWrites).toEqual([]);
    expect(errors).toEqual([]);
  });

  test(`responsive overflow matrix (${colorScheme})`, async ({ page }) => {
    await page.emulateMedia({ colorScheme });
    await mockReadiness(page);
    await page.route("**/api/v1/health", (r) =>
      r.fulfill({ json: { status: "ok" } }),
    );
    for (const vp of viewports) {
      await page.setViewportSize(vp);
      await page.goto("/");
      await expect(page.locator("#hero-heading")).toBeVisible();
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth + 1,
      );
      expect(overflow, `${colorScheme} overflow at ${vp.width}px`).toBe(false);
    }
  });
}
