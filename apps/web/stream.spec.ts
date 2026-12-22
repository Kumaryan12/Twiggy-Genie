import { test, expect, type Page } from "@playwright/test";
import { writeFile } from "node:fs/promises";

test.skip(process.env.TWIGGY_STREAM !== "1", "Needs seeded local Docker");
const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });

async function open(page: Page) {
  await page.addInitScript(() => {
    const original = window.fetch;
    const stats: Array<{ kind: string; at: number; lag: number }> = [];
    Object.assign(window, { streamStats: stats });
    window.fetch = async (...args) => {
      const request = String(args[0]);
      if (request.endsWith("/turns")) performance.mark("submitted");
      const res = await original(...args);
      if (res.headers.get("content-type")?.includes("text/event-stream")) {
        const copy = res.clone();
        void (async () => {
          const reader = copy
            .body!.pipeThrough(new TextDecoderStream())
            .getReader();
          let buf = "";
          try {
            for (;;) {
              const { value, done } = await reader.read();
              if (done) break;
              buf += value;
              const parts = buf.split("\n\n");
              buf = parts.pop()!;
              for (const frame of parts) {
                if (!frame.startsWith("id: ")) continue;
                const ev = JSON.parse(frame.split("data: ")[1]);
                stats.push({
                  kind: ev.type,
                  at: Math.round(performance.now()),
                  lag: Date.now() - Date.parse(ev.timestamp),
                });
              }
            }
          } catch {
            return;
          }
        })();
      }
      return res;
    };
  });
  await page.goto("/genie");
  await button(page, "Start evaluation").click();
  await expect(page.getByLabel("Message", { exact: true })).toBeVisible();
}
function readings(p: Page) {
  return p.evaluate(
    () =>
      Reflect.get(window, "streamStats") as {
        kind: string;
        at: number;
        lag: number;
      }[],
  );
}
async function send(p: Page, text: string) {
  await p.getByLabel("Message", { exact: true }).fill(text);
  await button(p, "Send").click();
}
async function capture(p: Page, name: string) {
  if (process.env.TWIGGY_CAPTURE === "1")
    await p.screenshot({
      path: "../../docs/screenshots/stream/" + name + ".png",
      animations: "disabled",
    });
}
for (const width of [390, 1440]) {
  test(
    "stream cart, child review and external cancellation " + width,
    async ({ page: p }) => {
      await p.setViewportSize({ width, height: 900 });
      await open(p);
      await send(p, "/add D0001 6");
      await expect
        .poll(async () =>
          (await readings(p)).some((x) => x.kind === "cart.updated"),
        )
        .toBeTruthy();
      await expect(p.locator(".live")).toHaveCount(0);
      await p.locator(".turn details").first().locator("summary").click();
      await capture(p, "trace-" + width);
      await send(p, "/preview");
      await expect(button(p, "Approve")).toBeEnabled();
      expect(
        (await readings(p)).some((x) => x.kind === "approval.required"),
      ).toBeTruthy();
      await button(p, "Approve").click();
      await expect(button(p, "Approve high-value order")).toBeVisible();
      await expect(p.getByRole("link", { name: "Track order" })).toHaveCount(0);
      await button(p, "Approve high-value order").click();
      await p.getByRole("link", { name: "Track order" }).click();
      await expect(p.locator(".timeline")).toContainText("PLACED");
      const other = await p.context().newPage();
      await other.goto(p.url());
      await button(other, "Cancel order").click();
      await button(other, "Confirm cancellation").click();
      await expect(p.locator(".timeline")).toContainText("CANCELLED", {
        timeout: 12000,
      });
      expect(
        (await readings(p)).some((x) => x.kind === "order.progress"),
      ).toBeTruthy();
      await other.close();
    },
  );
}
test("fallback after interrupted SSE without resubmission", async ({
  page: p,
}) => {
  await open(p);
  let writes = 0;
  p.on("request", (r) => {
    if (r.url().endsWith("/turns")) writes++;
  });
  await p.route("**/events?after=*", (r) => r.abort(), { times: 1 });
  await send(p, "/add D0001 1");
  await expect(p.locator(".right .qty select")).toHaveValue("1");
  await p.reload();
  await expect(p.locator(".right .qty select")).toHaveValue("1");
  expect(writes).toBe(1);
});
if (process.env.TWIGGY_GROQ === "1")
  test("real incremental Groq stream and reload", async ({ page: p }) => {
    test.setTimeout(90000);
    await p.setViewportSize({ width: 1440, height: 920 });
    await open(p);
    let writes = 0;
    p.on("request", (r) => {
      if (r.url().endsWith("/turns")) writes++;
    });
    await send(p, "Show me the menu at R001");
    await expect(p.locator(".live")).toContainText("Understanding", {
      timeout: 10000,
    });
    const live = await readings(p);
    expect(live.some((x) => x.kind === "tool.completed")).toBeTruthy();
    expect(live.some((x) => x.kind === "turn.completed")).toBeFalsy();
    const before = await p.evaluate(() => ({
      submitted: performance.getEntriesByName("submitted")[0].startTime,
      rendered: performance.now(),
    }));
    await capture(p, "live");
    await p.reload();
    await expect(p.locator(".turn .food").first()).toBeVisible({
      timeout: 65000,
    });
    const after = await readings(p);
    expect(after.some((x) => x.kind === "turn.completed")).toBeTruthy();
    expect(writes).toBe(1);
    const end = await p.evaluate(() => ({
      now: performance.now(),
      origin: performance.timeOrigin,
    }));
    const rows = {
      first_ms: Math.round(live[0].at - before.submitted),
      tool_ms: Math.round(
        live.find((x) => x.kind === "tool.started")!.at - before.submitted,
      ),
      visible_progress_ms: Math.round(before.rendered - before.submitted),
      replayed_events: after.length,
      reload_first_ms: after[0].at,
      reload_to_cards_ms: Math.round(end.now),
      journal_to_browser_ms: live.map((x) => x.lag),
    };
    await writeFile("/tmp/t11-browser.json", JSON.stringify(rows));
  });
if (process.env.TWIGGY_FAST === "1")
  test("simulator advances over production proxy", async ({ page: p }) => {
    test.setTimeout(90000);
    await open(p);
    await send(p, "/add D0001 1");
    await expect(p.locator(".right .qty select")).toHaveValue("1");
    await send(p, "/preview");
    await button(p, "Approve").click();
    await p.getByRole("link", { name: "Track order" }).click();
    await expect(p.locator(".timeline")).toContainText("DELIVERED", {
      timeout: 75000,
    });
    const events = (await readings(p)).filter(
      (x) => x.kind === "order.progress",
    );
    expect(events.length).toBeGreaterThan(0);
    await writeFile(
      "/tmp/t11-tracking.json",
      JSON.stringify(events.map((e) => e.lag)),
    );
  });

test("order fallback and sign-out stop subscriptions in other tabs", async ({
  page: p,
}) => {
  await open(p);
  await send(p, "/add D0001 1");
  await expect(p.locator(".right .qty select")).toHaveValue("1");
  await send(p, "/preview");
  await button(p, "Approve").click();
  await p.route("**/orders/*/events?*", (r) => r.abort());
  await p.getByRole("link", { name: "Track order" }).click();
  await expect(p.getByText(/Live updates interrupted/)).toBeVisible();
  const other = await p.context().newPage();
  await other.goto(p.url());
  await button(other, "Cancel order").click();
  await button(other, "Confirm cancellation").click();
  await expect(p.locator(".timeline")).toContainText("CANCELLED", {
    timeout: 15000,
  });
  await button(other, "Sign out").click();
  await expect(p.getByText(/Session ended/)).toBeVisible();
  await other.close();
});
