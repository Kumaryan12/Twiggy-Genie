# Twiggy Genie — Demo guide & technical walkthrough

Use this guide for a crisp 5–7 minute demonstration against the local seeded stack (currently at **`294dcf8`**) or the hosted Render/Vercel deployment (once promoted from `8e1ea8e`).

## Pre-demo checklist

- Warm up the Render backend if using hosted URLs (`curl -fsS https://twiggy-genie-api-6mtk.onrender.com/ready`).
- Note live Bengaluru opening hours (**10:00–23:00 IST** for `R001`); outside opening hours, use `availability=all` to show closed items blocked safely.
- Use fresh passwordless evaluation accounts (**Start evaluation** creates a Bengaluru vegetarian user excluding peanuts with a ₹5,000 budget).
- Do not spend unexpected Groq quota during dry runs; local `/cart`, `/add D0001 1`, and `/preview` commands work deterministically without a provider key.

## Suggested demo flow (6 minutes)

1. **Problem & architecture (30 s)**
   - Show the landing page (`/`) and explain the core boundary: *LLM plans; deterministic backend enforces; only explicit user clicks approve purchases.*
2. **Safe discovery & diet/allergen enforcement (60 s)**
   - Open `/explore`. Show vegetarian + peanut-free results, explicit allergen tags, and unknown allergen metadata blocking restricted users rather than guessing safety.
   - Show IST time-of-day recommendations (note optional Open-Meteo weather ranking is behind `WEATHER_RECOMMENDATIONS_ENABLED=false`).
3. **Conversational ordering, streaming & independent approval (90 s)**
   - Open `/genie`. Submit a request (or `/add D0001 1` + `/preview` in evaluation mode without inference).
   - Point out the live SSE tool trace crossing authenticated `/mcp`, then show the approval dialog displaying the authoritative bill summary and expiry (**no raw confirmation ID sent to browser**).
   - Approve once for `≤ ₹2,000`, then show `/orders/[id]` live fulfilment timeline and cancellation window.
4. **High-value second approval (`> ₹2,000`) (60 s)**
   - Add quantity `6` of `D0001` (`₹2,058`) and preview.
   - Click **Approve** once → highlight `additional_confirmation_required` (no order created yet!) → click **Approve high-value order** to place.
5. **Shared group ordering & safety locking (90 s)**
   - Open `/groups` → **Create group order**. Show the fragment invite link (`/groups/join#token=...`, SHA-256 digest stored in DB, clearable/revocable).
   - Join from a second browser context/profile. Highlight that **other participants' exact diet and allergen lists are hidden**, while shared-dish compatibility and generic `blocked_by` checks remain enforced.
   - Attempt a host review/approval; mention `group_cart_locked` and `group_checkout_required` block alternate REST, MCP, and Genie checkout paths from bypassing group revalidation.
6. **External MCP & developer docs (30 s)**
   - Show `/developers` and list the 16 static, closed-schema MCP tools available at `/mcp`.

## High-value technical walkthrough topics

- **Why MCP sits between LangGraph and domain services**: Ensures Genie and external MCP clients obey identical JWT auth, DNS/origin checks, closed schemas, and deterministic policy rules.
- **How prompt injection is neutralized**: Catalogue descriptions are deferred/excluded from discovery queries and model-facing payloads; `place_order` is absent from model schemas; natural-language text can never authorize checkout.
- **How group ordering stays deadlock-free & leak-free**: Strict lock order (`group_orders` → sorted `user_profiles` → `carts` → `cart_items` → catalogue → `order_confirmations`); `CartService`/`Checkout` lock `user_profiles` → `carts` and run a plain `SELECT` on `group_orders`.
- **How official evaluation results are reported honestly**:
  - Phase 12 baseline: **31/40 (77.5%)** on `openai/gpt-oss-120b`.
  - Phase 13 official rerun: **38/40 (95.0%)** on `openai/gpt-oss-120b` (0 provider failures, 0 observed committed safety violations, $0.03956 estimated). Remaining failures: case 5 (budget contradiction) and case 36 (unknown cuisine).
  - Be explicit that Phases 18–20B (Hinglish, mocked browser voice, IST/weather ranking, and group ordering) were verified by deterministic/mocked and local loopback tests (`559` backend tests, `27` live local Playwright tests), **not** by a rerun of the official 40-case or live hosted multilingual Groq evaluation.
