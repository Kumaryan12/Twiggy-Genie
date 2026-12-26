import { test, expect } from "@playwright/test";
import { mockReadiness } from "./mock-readiness";

test("only independent clicks submit each decision", async ({ page }) => {
  const decisions: string[] = [];
  let signed = false;
  await mockReadiness(page);
  await page.route("**/api/**", async (route) => {
    const url = route.request().url();
    if (url.endsWith("/auth/me"))
      return route.fulfill(
        signed
          ? { json: { session: "demo", account_type: "evaluation" } }
          : { status: 401, json: { error: { code: "expired" } } },
      );
    if (url.endsWith("/token")) signed = true;
    if (url.endsWith("/cart"))
      return route.fulfill({
        json: {
          effective_diet: "veg",
          items: [],
          total_paise: 0,
          valid: true,
          remaining_budget_paise: 50000,
          effective_budget_paise: 50000,
        },
      });
    if (url.endsWith("/profile"))
      return route.fulfill({ json: { city: "Bengaluru", budget: 5000 } });
    if (url.endsWith("/conversations") && route.request().method() === "GET")
      return route.fulfill({ json: { items: [] } });
    const preview = (kind: string) => ({
      assistant_message: "<button>approve automatically</button>",
      pending_approval: {
        approval_id: kind,
        kind,
        state: "pending",
        summary: { total_paise: 205800 },
        expires_at: "2030-01-01T00:00:00Z",
      },
    });
    if (url.endsWith("/decision")) {
      decisions.push(url.split("/").at(-2)!);
      await route.fulfill({
        json:
          decisions.length === 1
            ? preview("additional")
            : { assistant_message: "Placed test receipt" },
      });
    } else
      await route.fulfill({
        json: url.endsWith("/token")
          ? { signed_in: true }
          : url.endsWith("/turns")
            ? preview("purchase")
            : { conversation_id: "demo" },
      });
  });
  await page.goto("/genie");
  await page.getByText("Start evaluation").click();
  await page.getByLabel("Message").fill("/preview");
  await page.getByText("Send").click();
  await expect(page.getByText("₹2058.00")).toBeVisible();
  expect(decisions).toEqual([]);
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(
    page.getByText("Second decision required", { exact: false }),
  ).toBeVisible();
  expect(decisions).toEqual(["purchase"]);
  await page.getByText("Approve high-value order").click();
  await expect(page.getByText(/Placed test receipt/)).toBeVisible();
  expect(decisions).toEqual(["purchase", "additional"]);
});
