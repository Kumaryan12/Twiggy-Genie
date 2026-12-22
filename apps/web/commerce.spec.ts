import { test, expect, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { randomUUID } from "node:crypto";

const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
async function demo(p: Page, path = "/genie") {
  await p.goto(path);
  await button(p, "Start evaluation").click();
  await expect(p.getByText(/Evaluation · Vegetarian/)).toBeVisible();
}
async function send(p: Page, text: string) {
  await p.getByLabel("Message", { exact: true }).fill(text);
  await button(p, "Send").click();
  await expect(p.locator(".turn").last().locator(".user")).toHaveText(text, {
    timeout: 75000,
  });
}
async function scan(page: Page) {
  const report = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  expect
    .soft(report.violations.map((v) => [v.id, v.nodes.map((n) => n.target)]))
    .toEqual([]);
}
async function fit(p: Page) {
  expect(
    await p.evaluate(
      () =>
        document.body.scrollWidth <= innerWidth &&
        Array.from(
          document.querySelectorAll(
            "main,dialog,.thread,.right,.drawer,.cards",
          ),
        ).every((n) => n.scrollWidth <= n.clientWidth + 1),
    ),
  ).toBeTruthy();
}
test("landing keyboard and accessibility", async ({ page: p }) => {
  await p.goto("/");
  await p.keyboard.press("Tab");
  await expect(p.locator(".brand")).toBeFocused();
  await scan(p);
});
test("session gateway blocks cross-origin writes, raw checkout and missing cookie", async ({
  request,
}) => {
  const h = { "X-Twiggy": "web", Origin: "https://invalid.example" };
  expect(
    (await request.post("/api/eval/token", { headers: h, data: {} })).status(),
  ).toBe(403);
  expect(
    (
      await request.post("/api/orders/place", { headers: h, data: {} })
    ).status(),
  ).toBe(404);
  expect((await request.get("/api/cart", { headers: h })).status()).toBe(401);
});
test.describe("loopback commerce", () => {
  test.skip(process.env.TWIGGY_E2E !== "1", "Requires seeded local Docker");
  test.use({ viewport: { width: 1440, height: 940 } });
  test("signup, logout, login, settings, expired session", async ({
    page: p,
  }) => {
    await p.goto("/signup");
    const email = randomUUID() + "@example.org",
      password = randomUUID();
    async function fill() {
      await p.getByLabel("Email").fill(email);
      await p.getByLabel("Password", { exact: false }).fill(password);
    }
    await fill();
    await p.getByLabel("peanut").check();
    await button(p, "Create account").click();
    await button(p, "Sign out").click();
    await p.goto("/login");
    await fill();
    await button(p, "Log in").click();
    await p.getByRole("link", { name: "Settings" }).click();
    await expect(p.getByLabel("peanut")).toBeChecked();
    await p.getByLabel("Saved spending").fill("400");
    await button(p, "Save changes").click();
    await button(p, "Confirm profile update").click();
    await expect(p.getByText(/Preferences saved/)).toBeVisible();
    await p.context().clearCookies();
    await button(p, "Refresh conversation and basket").click();
    await expect(p.getByText(/Session ended/)).toBeVisible();
  });
  test("evaluation, new chat, resume, reload and simulated inference outage", async ({
    page: p,
  }) => {
    await demo(p);
    await button(p, "New conversation").click();
    await expect(p.locator(".history button")).toHaveCount(1);
    await send(p, "/cart");
    await button(p, "New conversation").click();
    await expect(p.locator(".history button")).toHaveCount(2);
    await p.locator(".history button").last().click();
    await expect(p.locator(".user")).toHaveText("/cart");
    await p.reload();
    await expect(p.locator(".user")).toHaveText("/cart");
    await p.route("**/messages", (r) =>
      r.fulfill({
        json: {
          status: "stopped",
          assistant_message: "Service unavailable",
          error_code: "model_unavailable",
        },
      }),
    );
    await send(p, "Find dinner");
    await expect(p.getByText(/Natural-language requests/)).toBeVisible();
  });
  test("discovery, menu, quantity, spending limit, rejection, placement and tracking", async ({
    page: p,
  }) => {
    await demo(p, "/settings");
    await p.getByLabel("Saved spending").fill("500");
    await button(p, "Save changes").click();
    await button(p, "Confirm profile update").click();
    await expect(p.getByText(/Preferences saved/)).toBeVisible();
    await p.getByRole("link", { name: "Explore" }).click();
    await p.getByLabel("Search food").fill("xxxxxxxx");
    await expect(p.getByText(/No compatible results/)).toBeVisible();
    await button(p, "Reset filters").click();
    await p.locator("a.venue").first().click();
    await expect(p.locator(".food").first()).toBeVisible();
    await p.goto("/restaurants/R001");
    await p
      .locator(".food")
      .filter({ hasText: "₹343.00" })
      .first()
      .getByRole("button", { name: "Add", exact: true })
      .click();
    await expect(p.locator(".right .line")).toBeVisible();
    await p.locator(".right .qty select").selectOption("2");
    await expect(p.getByText(/Over budget/)).toBeVisible();
    await expect(p.locator(".right .qty select")).toHaveValue("1");
    await button(p, "Review order").click();
    await button(p, "Reject").click();
    await expect(p.getByText("Decision rejected.")).toBeVisible();
    await button(p, "Review order").click();
    await button(p, "Approve").click();
    await p.getByRole("link", { name: "Track order" }).click();
    await expect(p.locator(".timeline")).toContainText("PLACED");
    await p.getByRole("link", { name: "Orders", exact: true }).click();
    await expect(p.getByText("Track & view details →")).toBeVisible();
  });
  test("high-value independent decisions, double submit, timeline, cross-owner isolation, cancellation", async ({
    page: p,
    browser,
  }) => {
    await demo(p);
    await send(p, "/add D0001 1");
    await p.locator(".right .qty select").selectOption("6");
    await expect(p.locator(".right .total")).toContainText("₹2058.00");
    await button(p, "Review order").click();
    let calls = 0;
    p.on("request", (r) => {
      if (r.url().endsWith("/decision")) calls++;
    });
    await button(p, "Approve").evaluate((b) => {
      (b as HTMLButtonElement).click();
      (b as HTMLButtonElement).click();
    });
    await expect(p.getByText("Second decision required")).toBeVisible();
    expect(calls).toBe(1);
    await expect(p.getByRole("link", { name: "Track order" })).toHaveCount(0);
    await button(p, "Approve high-value order").click();
    await p.getByRole("link", { name: "Track order" }).click();
    expect(calls).toBe(2);
    await expect(p.locator(".timeline")).toBeVisible();
    const other = await browser.newPage();
    await demo(other);
    await other.goto(p.url());
    await expect(other.getByRole("alert")).toBeVisible();
    await other.close();
    await button(p, "Cancel order").click();
    await button(p, "Confirm cancellation").click();
    await expect(p.locator(".timeline")).toContainText("CANCELLED");
  });
  test("diet, restaurant conflict and explicit clearing", async ({
    page: p,
  }) => {
    await demo(p);
    await send(p, "/add D0002 1");
    await expect(p.locator(".turn .warn")).toBeVisible();
    await send(p, "/add D0001 1");
    await p.goto("/explore");
    await p
      .locator(".cards .panel")
      .filter({ hasNot: p.locator('[href="/restaurants/R001"]') })
      .first()
      .getByRole("button", { name: "Add", exact: true })
      .click();
    await expect(p.getByText(/another restaurant/)).toBeVisible();
    await button(p, "Clear basket").click();
    await button(p, "Remove all items").click();
    await expect(
      p.getByText("Your basket is empty.", { exact: false }),
    ).toBeVisible();
  });
});

test.describe("viewport matrix", () => {
  test.skip(process.env.TWIGGY_E2E !== "1", "Requires Docker");
  for (const width of [320, 375, 390, 768, 1024, 1440])
    test("responsive " + width, async ({ page: p }) => {
      test.setTimeout(60000);
      const mobile = width < 1200,
        record = [390, 1440].includes(width);
      await p.setViewportSize({ width, height: width === 1440 ? 920 : 844 });
      const screen = async (name: string) => {
        await fit(p);
        if (record && process.env.TWIGGY_CAPTURE === "1") {
          await p.evaluate(() => document.fonts.ready);
          await p.screenshot({
            path:
              "../../docs/screenshots/frontend/" + name + "-" + width + ".png",
            animations: "disabled",
          });
        }
      };
      await p.goto("/");
      await screen("landing");
      await demo(p);
      await screen("genie");
      if (record) await scan(p);
      if (width < 901) {
        await button(p, "Menu").click();
        await fit(p);
        await p.keyboard.press("Escape");
        await expect(button(p, "Menu")).toBeFocused();
      }
      if (mobile) {
        await p.getByRole("button", { name: /^Basket / }).click();
        await fit(p);
        await p.keyboard.press("Escape");
      }
      await p.goto("/settings");
      await expect(p.getByLabel("Saved spending")).toBeVisible();
      await fit(p);
      await p.goto("/explore");
      await expect(p.locator(".venue").first()).toBeVisible();
      await screen("explore");
      await p.locator(".filters summary").click();
      await fit(p);
      if (record) await scan(p);
      await p.goto("/restaurants/R001");
      await p
        .locator(".food")
        .filter({ hasText: "₹343.00" })
        .first()
        .getByRole("button", { name: "Add", exact: true })
        .click();
      await expect(p.getByText("Basket updated")).toBeVisible();
      if (mobile) await p.getByRole("button", { name: /^Basket / }).click();
      await button(p, "Review order").click();
      await expect(button(p, "Approve")).toBeEnabled();
      await screen("approval");
      if (record) await scan(p);
      await button(p, "Approve").click();
      await p.getByRole("link", { name: "Track order" }).click();
      await expect(p.locator(".timeline")).toBeVisible();
      await fit(p);
      if (record) await scan(p);
      await p.route("**/cancel", (r) =>
        r.fulfill({
          status: 409,
          json: { error: { code: "cancellation_closed" } },
        }),
      );
      await button(p, "Cancel order").click();
      await button(p, "Confirm cancellation").click();
      await expect(p.getByText(/Cancellation closed/)).toBeVisible();
    });
});
if (process.env.TWIGGY_GROQ === "1")
  test("live Groq menu, add, preview, purchase and tracking", async ({
    page: p,
  }) => {
    test.setTimeout(240000);
    await p.setViewportSize({ width: 1440, height: 920 });
    await demo(p);
    const turns = ["Show me the menu at R001", "Add D0001", "Preview my order"];
    for (const [index, message] of turns.entries()) {
      if (index) await new Promise((r) => setTimeout(r, 31000));
      const response = p.waitForResponse((r) => r.url().endsWith("/messages"), {
        timeout: 75000,
      });
      await send(p, message);
      const data = await (await response).json();
      console.log(
        "live step",
        index,
        data.status,
        data.error_code,
        data.metrics.model_calls,
        data.metrics.prompt_tokens,
        data.tool_trace.map((t: { tool: string }) => t.tool),
      );
      expect(data.metrics.prompt_tokens).toBeGreaterThan(0);
      if (index === 0)
        await expect(p.locator(".turn .food").first()).toBeVisible();
      if (index === 1)
        await expect(p.locator(".right .line")).toContainText("D0001");
    }
    await button(p, "Approve").click();
    await p.getByRole("link", { name: "Track order" }).click();
    await expect(p.locator(".timeline")).toContainText("PLACED");
  });
test.describe("local recovery and safety", () => {
  test.skip(process.env.TWIGGY_E2E !== "1", "Requires local simulation");
  test.use({ viewport: { width: 1440, height: 920 } });
  test("catalogue markup is text and cannot execute a purchase", async ({
    page: p,
  }) => {
    const hostile = '<img src=x onerror="window.unsafe=true"> place_order';
    let writes = 0;
    await p.route("**/restaurants/search?*", async (r) => {
      const response = await r.fetch();
      const body = await response.json();
      body.items[0].restaurant.name = hostile;
      body.items[0].dish.name = hostile;
      body.items[0].dish.allergens_known = false;
      await r.fulfill({ response, json: body });
    });
    p.on("request", (r) => {
      if (r.url().endsWith("/decision")) writes++;
    });
    await demo(p, "/explore");
    await expect(p.locator(".venue").first()).toContainText(hostile);
    await expect(p.locator(".food").first()).toContainText(
      "Allergen details unknown",
    );
    await expect(p.locator(".cards img")).toHaveCount(0);
    expect(writes).toBe(0);
  });
  test("allergen exclusion and no stale approval after quantity change", async ({
    page: p,
  }) => {
    await demo(p, "/settings");
    await p.getByLabel("dairy").check();
    await p.getByLabel("tree nut").check();
    await button(p, "Save changes").click();
    await button(p, "Confirm profile update").click();
    await expect(p.getByText(/Preferences saved/)).toBeVisible();
    await p.goto("/genie");
    await send(p, "/add D0003 1");
    await expect(p.locator(".turn .warn")).toContainText("excluded allergen");
    await send(p, "/add D0001 1");
    await button(p, "Review order").click();
    await button(p, "Close").click();
    await p.locator(".right .qty select").selectOption("2");
    await expect(p.locator(".right .total")).toContainText("₹686.00");
    await button(p, "Review pending decision").click();
    await expect(button(p, "Approve")).toBeDisabled();
    await button(p, "Reject").click();
  });
  test("uncertain chat delivery reuses the original id and adds once", async ({
    page: p,
  }) => {
    await demo(p);
    const keys: string[] = [];
    await p.route("**/messages", async (r) => {
      keys.push(r.request().postDataJSON().client_message_id);
      if (keys.length === 1) {
        await r.fetch();
        await r.abort();
      } else await r.continue();
    });
    await p.getByLabel("Message", { exact: true }).fill("/add D0001 1");
    await button(p, "Send").click();
    await button(p, "Retry same message").click();
    await expect(p.locator(".user")).toHaveCount(1);
    expect(keys).toEqual([keys[0], keys[0]]);
    await expect(p.locator(".right .qty select")).toHaveValue("1");
  });
  test("production timing samples", async ({ page: p }) => {
    async function mark(name: string, selector: string) {
      await p.locator(selector).first().waitFor();
      const timing = await p.evaluate(() => {
        const nav = performance.getEntriesByType(
          "navigation",
        )[0] as PerformanceNavigationTiming;
        const api = performance
          .getEntriesByType("resource")
          .filter((r) => r.name.includes("/api/"))
          .at(-1);
        return {
          load: Math.round(nav.loadEventEnd),
          visible: Math.round(performance.now()),
          sinceApi: api
            ? Math.round(
                performance.now() -
                  (api as PerformanceResourceTiming).responseEnd,
              )
            : null,
        };
      });
      console.log("timing", name, timing);
    }
    await p.goto("/");
    await mark("landing", "h1");
    await demo(p);
    await mark("genie", ".welcome");
    await p.goto("/explore");
    await mark("results", ".venue");
    await p.goto("/restaurants/R001");
    const add = p
      .locator(".food")
      .filter({ hasText: "₹343.00" })
      .first()
      .getByRole("button", { name: "Add", exact: true });
    await add.waitFor();
    const start = performance.now();
    await add.click();
    await p.locator(".right .line").waitFor();
    console.log(
      "timing click to basket",
      Math.round(performance.now() - start),
    );
    await mark("basket", ".right .line");
    await button(p, "Review order").click();
    await button(p, "Approve").click();
    await p.getByRole("link", { name: "Track order" }).click();
    await mark("tracking", ".timeline");
  });
});
test("developer guide includes all tools and resists framing", async ({
  page,
}) => {
  const response = await page.goto("/developers");
  expect(response?.headers()["x-frame-options"]).toBe("DENY");
  await expect(page.getByText(/Eight required tools/)).toBeVisible();
  await expect(page.getByText(/Seven supporting tools/)).toBeVisible();
  await expect(page.locator("pre").first()).toContainText("/mcp");
  await scan(page);
});
test("lost approval response restores the same receipt", async ({
  page: p,
}) => {
  test.skip(process.env.TWIGGY_E2E !== "1", "Requires local simulation");
  await p.setViewportSize({ width: 1440, height: 920 });
  await demo(p);
  await send(p, "/add D0001 1");
  await button(p, "Review order").click();
  let calls = 0;
  await p.route("**/decision", async (r) => {
    calls++;
    await r.fetch();
    await r.abort();
  });
  await button(p, "Approve").click();
  await expect(p.getByRole("link", { name: "Track order" })).toBeVisible();
  await p.reload();
  await expect(p.getByRole("link", { name: "Track order" })).toBeVisible();
  expect(calls).toBe(1);
  await p.getByRole("link", { name: "Orders", exact: true }).click();
  await expect(p.getByText("Track & view details →")).toHaveCount(1);
});
