import type { Page } from "@playwright/test";

// Standalone UI tests run without a seeded API.
export async function mockReadiness(page: Page) {
  await page.route("**/ready", (route) =>
    route.fulfill({ json: { status: "ready" } }),
  );
}
