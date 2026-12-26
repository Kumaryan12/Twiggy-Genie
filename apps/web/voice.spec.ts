import { expect, test, type Page } from "@playwright/test";
import { mockReadiness } from "./mock-readiness";

async function openGenie(page: Page, submitted: string[]) {
  await mockReadiness(page);
  await page.route("**/api/**", async (route) => {
    const { pathname } = new URL(route.request().url());
    if (pathname.endsWith("/auth/me"))
      return route.fulfill({
        json: { session: "voice-test", account_type: "evaluation" },
      });
    if (pathname.endsWith("/profile"))
      return route.fulfill({
        json: { city: "Bengaluru", budget: 5000, diet: "veg" },
      });
    if (pathname.endsWith("/cart"))
      return route.fulfill({
        json: {
          items: [],
          total_paise: 0,
          valid: true,
          effective_budget_paise: 500000,
        },
      });
    if (pathname.endsWith("/turns")) {
      submitted.push(route.request().postDataJSON().message);
      return route.fulfill({
        json: {
          assistant_message: "Basket update ho gayi hai. (D0001)",
          tool_trace: [
            {
              tool: "update_cart_item",
              label: "private tool trace",
              outcome: "success",
            },
          ],
        },
      });
    }
    if (route.request().method() === "POST")
      return route.fulfill({
        json: { conversation_id: "voice-test", messages: [] },
      });
    return route.fulfill({ json: { items: [] } });
  });
  await page.goto("/genie");
  await expect(page.getByLabel("Message")).toBeVisible();
}

test("mobile voice input needs a click, handles denial and leaves the transcript editable", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => {
    let starts = 0;
    let receivedLanguage = "";
    class Recognition {
      lang = "";
      onstart?: () => void;
      onspeechend?: () => void;
      onend?: () => void;
      onresult?: (event: { results: { transcript: string }[][] }) => void;
      onerror?: (event: { error: string }) => void;
      start() {
        receivedLanguage = this.lang;
        if (++starts === 1) this.onerror?.({ error: "not-allowed" });
        else this.onstart?.();
      }
      stop() {
        this.onspeechend?.();
        setTimeout(() => {
          this.onresult?.({ results: [[{ transcript: "Haan order kar do" }]] });
          this.onend?.();
        }, 150);
      }
      abort() {
        this.onend?.();
      }
    }
    const played: { text: string; lang: string }[] = [];
    let cancels = 0;
    Object.defineProperties(window, {
      SpeechRecognition: { value: Recognition, configurable: true },
      voiceTest: {
        value: {
          starts: () => starts,
          lang: () => receivedLanguage,
          played,
          cancels: () => cancels,
        },
      },
      speechSynthesis: {
        value: {
          getVoices: () => [],
          speak: (utterance: SpeechSynthesisUtterance) =>
            played.push({ text: utterance.text, lang: utterance.lang }),
          cancel: () => {
            cancels++;
          },
        },
        configurable: true,
      },
    });
  });
  const submitted: string[] = [];
  await openGenie(page, submitted);
  const observed = () =>
    page.evaluate(() => {
      const state = (
        window as unknown as {
          voiceTest: {
            starts: () => number;
            lang: () => string;
            cancels: () => number;
            played: { text: string; lang: string }[];
          };
        }
      ).voiceTest;
      return {
        starts: state.starts(),
        lang: state.lang(),
        plays: state.played,
        cancels: state.cancels(),
      };
    });
  expect((await observed()).starts).toBe(0);
  await page.getByLabel("Voice input language").selectOption("hi-IN");
  const mic = page.getByRole("button", { name: "Start microphone" });
  await mic.click();
  await expect(page.getByText(/Microphone permission denied/)).toBeVisible();
  await mic.click();
  await expect(page.getByText("Listening…")).toBeVisible();
  await page.getByRole("button", { name: "Stop microphone" }).click();
  await expect(page.getByText("Processing speech…")).toBeVisible();
  await expect(page.getByLabel("Message")).toHaveValue("Haan order kar do");
  expect(submitted).toEqual([]);
  expect((await observed()).lang).toBe("hi-IN");
  expect(
    await page.evaluate(() => document.body.scrollWidth <= innerWidth + 1),
  ).toBe(true);
  await page.getByLabel("Message").fill("Mera budget 400 hai");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(
    page.getByText("Basket update ho gayi hai. (D0001)"),
  ).toBeVisible();
  expect(submitted).toEqual(["Mera budget 400 hai"]);
  expect((await observed()).plays).toEqual([]);
  await page.getByRole("button", { name: "Read final reply aloud" }).click();
  expect((await observed()).plays).toEqual([
    { text: "Basket update ho gayi hai.", lang: "hi-IN" },
  ]);
  await page.getByRole("button", { name: "Stop playback" }).click();
  expect((await observed()).cancels).toBe(2);
});

test("unsupported speech APIs leave the text composer usable", async ({
  page,
}) => {
  await page.addInitScript(() => {
    for (const name of [
      "SpeechRecognition",
      "webkitSpeechRecognition",
      "SpeechSynthesisUtterance",
    ])
      Object.defineProperty(window, name, {
        value: undefined,
        configurable: true,
      });
  });
  const submitted: string[] = [];
  await openGenie(page, submitted);
  await expect(page.getByText(/Microphone unavailable/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Read final reply aloud" }),
  ).toHaveCount(0);
  await page.getByLabel("Message").fill("Show my basket");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect.poll(() => submitted).toEqual(["Show my basket"]);
});
