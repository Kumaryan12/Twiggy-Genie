import { test, expect } from "@playwright/test";
import { mockReadiness } from "./mock-readiness";

test("session gateway blocks raw group checkout and unauthorized access", async ({
  request,
}) => {
  const gid = "00000000-0000-0000-0000-000000000000";
  const h = { "X-Twiggy": "web", Origin: "https://invalid.example" };
  expect(
    (
      await request.post(`/api/groups/${gid}/place`, { headers: h, data: {} })
    ).status(),
  ).toBe(404);
  expect(
    (
      await request.post(`/api/groups/${gid}/preview`, { headers: h, data: {} })
    ).status(),
  ).toBe(404);
  expect((await request.get("/api/groups", { headers: h })).status()).toBe(401);
  expect(
    (await request.post("/api/groups", { headers: h, data: {} })).status(),
  ).toBe(403);
});

test.describe("group ordering mobile & desktop UI", () => {
  test.skip(process.env.TWIGGY_E2E !== "1", "Requires seeded local Docker");
  test.use({ viewport: { width: 390, height: 844 } });

  test("create group, view invite link and stay responsive on mobile", async ({
    page,
  }) => {
    await page.goto("/groups");
    await page.getByRole("button", { name: "Start evaluation" }).click();
    await expect(
      page.getByRole("heading", { name: "Group orders", exact: true }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Create group order" }).click();
    await expect(
      page.getByRole("heading", { name: "Invite link ready" }),
    ).toBeVisible();
    const overflow = await page.evaluate(
      () => document.body.scrollWidth > window.innerWidth + 1,
    );
    expect(overflow).toBeFalsy();
  });
});

test("mobile group ordering views render cleanly without overflow", async ({
  page,
}) => {
  await mockReadiness(page);
  await page.setViewportSize({ width: 390, height: 844 });
  const gid = "11111111-1111-4111-8111-111111111111";
  const aid = "22222222-2222-4222-8222-222222222222";
  const iid1 = "33333333-3333-4333-8333-333333333333";
  const iid2 = "44444444-4444-4444-8444-444444444444";
  const now = new Date(Date.now() + 300000).toISOString();
  const mockView = {
    group_id: gid,
    status: "open",
    version: 2,
    city: "Bengaluru",
    restaurant_id: "R001",
    restaurant_name: "Spice Garden",
    is_host: true,
    invite_active: true,
    invite_expires_at: now,
    participants: [
      {
        display_name: "Host",
        role: "host",
        is_you: true,
        diet: "veg",
        allergens: ["peanut"],
      },
      {
        display_name: "Guest 2",
        role: "member",
        is_you: false,
        diet: null,
        allergens: null,
      },
    ],
    items: [
      {
        item_id: iid1,
        dish_id: "D0001",
        name: "Paneer Bowl",
        quantity: 1,
        shared: false,
        unit_price_paise: 34300,
        subtotal_paise: 34300,
        owner_display_name: "Host",
        is_owner: true,
        eligible: true,
        reasons: [],
        blocked_by: [],
      },
      {
        item_id: iid2,
        dish_id: "D0002",
        name: "Jain Dal",
        quantity: 2,
        shared: true,
        unit_price_paise: 20000,
        subtotal_paise: 40000,
        owner_display_name: "Guest 2",
        is_owner: false,
        eligible: true,
        reasons: [],
        blocked_by: [],
      },
    ],
    participant_totals: [
      {
        display_name: "Host",
        role: "host",
        is_you: true,
        item_count: 1,
        subtotal_paise: 34300,
      },
      {
        display_name: "Guest 2",
        role: "member",
        is_you: false,
        item_count: 2,
        subtotal_paise: 40000,
      },
    ],
    has_shared_restrictions: true,
    subtotal_paise: 74300,
    delivery_paise: 0,
    fees_paise: 0,
    total_paise: 74300,
    effective_budget_paise: 200000,
    remaining_budget_paise: 125700,
    requires_additional_confirmation: false,
    delivery: { eta_minutes: 28 },
    valid: true,
    reasons: [],
    order_id: null,
    order_reference: null,
    pending_approval: null,
  };
  await page.route("**/api/auth/me", (r) =>
    r.fulfill({
      json: { id: "u1", session: "s1", account_type: "evaluation" },
    }),
  );
  await page.route("**/api/profile", (r) =>
    r.fulfill({
      json: {
        city: "Bengaluru",
        budget: 2000,
        allergens: ["peanut"],
        diet: "veg",
        full_name: null,
        address: null,
      },
    }),
  );
  await page.route("**/api/cart", (r) =>
    r.fulfill({
      json: {
        cart_id: "c1",
        version: 0,
        status: "active",
        restaurant_id: null,
        restaurant_name: null,
        items: [],
        constraints: { max_eta: null, min_spice: null, max_spice: null },
        effective_diet: "veg",
        effective_allergens: ["peanut"],
        subtotal_paise: 0,
        delivery_paise: 0,
        fees_paise: 0,
        total_paise: 0,
        effective_budget_paise: 200000,
        remaining_budget_paise: 200000,
        valid: true,
        reasons: [],
      },
    }),
  );
  await page.route("**/api/genie/conversations", (r) =>
    r.fulfill({ json: { items: [] } }),
  );
  await page.route("**/api/groups", (r) =>
    r.request().method() === "POST"
      ? r.fulfill({
          status: 201,
          json: {
            ...mockView,
            invite_token: "sampletoken1234567890",
            invite_path: "/groups/join#token=sampletoken1234567890",
          },
        })
      : r.fulfill({
          json: [
            {
              group_id: gid,
              status: "open",
              version: 2,
              city: "Bengaluru",
              restaurant_id: "R001",
              restaurant_name: "Spice Garden",
              is_host: true,
              participant_count: 2,
              item_count: 3,
              total_paise: 74300,
              order_id: null,
              order_reference: null,
              updated_at: now,
            },
          ],
        }),
  );
  await page.route(`**/api/groups/${gid}`, (r) =>
    r.fulfill({ json: mockView }),
  );
  await page.route(`**/api/groups/${gid}/review`, (r) =>
    r.fulfill({
      json: {
        ...mockView,
        status: "locked",
        pending_approval: {
          approval_id: aid,
          kind: "purchase",
          state: "pending",
          expires_at: now,
          summary: {
            restaurant_name: "Spice Garden",
            subtotal_paise: 74300,
            delivery_paise: 0,
            fees_paise: 0,
            total_paise: 74300,
            requires_additional_confirmation: false,
            items: [
              { name: "Paneer Bowl", quantity: 1, subtotal_paise: 34300 },
              { name: "Jain Dal", quantity: 2, subtotal_paise: 40000 },
            ],
          },
        },
      },
    }),
  );
  await page.route("**/api/restaurants/**", (r) =>
    r.fulfill({
      json: {
        restaurant: {
          id: "R001",
          name: "Spice Garden",
          cuisine: "Indian",
          available: true,
        },
        items: [],
      },
    }),
  );

  // /groups
  await page.goto("/groups");
  await expect(
    page.getByRole("heading", { name: "Group orders", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Create group order" }).click();
  await expect(
    page.getByRole("heading", { name: "Invite link ready" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.body.scrollWidth <= window.innerWidth + 1,
    ),
  ).toBeTruthy();

  // /groups/join clears URL fragment token
  await page.goto("/groups/join#token=sampletoken1234567890");
  await expect(
    page.getByRole("heading", { name: "Join group order" }),
  ).toBeVisible();
  await expect(page.getByLabel("Invite token")).toHaveValue(
    "sampletoken1234567890",
  );
  expect(await page.evaluate(() => window.location.hash)).toBe("");

  // /groups/[id] displays contributions, combined total, and host checkout dialog
  await page.goto(`/groups/${gid}`);
  await expect(page.getByText("Paneer Bowl · Individual")).toBeVisible();
  await expect(page.getByText("Jain Dal · Shared")).toBeVisible();
  await expect(page.getByText("Combined total")).toBeVisible();
  // Cross-participant item has no Remove button, own item does.
  await expect(
    page.getByRole("button", { name: "Remove Paneer Bowl" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Remove Jain Dal" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Review & approve checkout" }).click();
  await expect(
    page.getByRole("heading", { name: "Review group checkout" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => document.body.scrollWidth <= window.innerWidth + 1,
    ),
  ).toBeTruthy();
});
