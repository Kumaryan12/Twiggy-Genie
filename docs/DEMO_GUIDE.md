# Twiggy Genie — Demo guide & technical walkthrough

## Technical walkthrough reference

**Problem.** A customer can express a craving in one sentence, but ordering still requires a compatible dish at an open restaurant, a price within budget and a deliberate purchase decision. Twiggy simulates that journey from discovery to delivery.

**Request path.** Vercel serves Next.js and its session gateway. The browser uses an HttpOnly session. The gateway checks allowed routes, session binding and write origins. Render runs FastAPI and the fulfilment worker. The [system diagram](../ARCHITECTURE.md#system-architecture) shows how they share PostgreSQL 17.

**Agent.** LangGraph reads the active cart, handles deterministic commands such as `/cart`, and uses Groq for language planning when needed. Each proposed tool and its complete arguments must pass validation. Turn time and tool/model calls are bounded. A reconnect replays stored SSE events. It cannot rerun a partially completed turn. [Graph](../backend/app/genie/graph.py)

**MCP.** The official Python SDK serves Streamable HTTP at `/mcp`. Each request verifies the bearer identity. Sixteen closed schemas dispatch to shared services in bounded threads with fresh database sessions. Genie uses an authenticated client and exposes a restricted set of actions to the model. [Tool contracts](MCP_TOOL_REFERENCE.md)

**Safety.** Discovery applies all hard constraints to the same dish before ranking it. Unknown allergen metadata blocks restricted users. The server rechecks cart ownership, city, hours, diet, allergens and budget during checkout. Discovery excludes untrusted descriptions from model inputs. A saved cap remains binding even when a message asks for more.

**Approval.** A preview binds a confirmation to the owner, cart version, bill and expiry. Genie encrypts the recoverable secret and presents a safe summary. Only an authenticated decision can claim an approval. The controller invokes placement through MCP with a stable retry key. Above ₹2,000 the first decision produces another challenge with the original expiry. Only a verified PLACED receipt establishes purchase. [Controller](../backend/app/genie/approval.py)

**Database.** Versioned carts support concurrent edits. Transactions lock and revalidate the live records. Immutable order lines preserve purchase prices while separate fulfilment rows and append-only events record progress. Conversations, turns, replay events and approvals survive browser refreshes. Group checkout locks the finalized cart and rechecks participant restrictions.

**Measurement.** The Phase 13 run passed 38 of 40 official cases, with zero observed committed safety violations. Scoring checks structured discovery, clarifications, approval history and persisted orders. Failures stay in the denominator. Case 5's saved ₹400 limit prevented a high-value challenge. Case 36 failed on an unknown cuisine. Neither produced an order. [Scoring](EVALUATION_METHODOLOGY.md) · [Results](EVALUATION_RESULTS.md#phase-13-official-rerun)

**Debugging examples.** A clean CI checkout lacked Next.js image declarations. Generating types before `tsc` fixed the three import errors. For case 36, the sanitized trace showed an unsupported cuisine but omitted its literal value. Later code retries once when the request identifies one supported cuisine and asks for clarification when ambiguous. Targeted tests covered that change. The historical score stands. [Failure analysis](FAILURE_ANALYSIS.md#phase-16a-cuisine-recovery)

**AI assistance.** OpenAI Codex assisted with implementation, debugging, test execution, deployment checks and documentation. Groq supplies inference for the running agent. Deterministic service checks, CI, and the separate live benchmark provide evidence for the resulting behavior.

**Limitations and scaling.** The current deployment uses one API worker. Render can sleep, speech support varies by browser, weather defaults off and the simulation depends on catalogue metadata. Before scaling out, test lease expiry, idempotency, database connection budgets and simultaneous SSE replay across workers. The [release checklist](RELEASE_CHECKLIST.md) tracks database continuity and judge access.

## Local demonstration

Use the seeded loopback environment for the following six-minute demonstration, which creates test accounts and simulated orders. The separate [hosted verification plan](RELEASE_CHECKLIST.md#bounded-hosted-verification-plan) stops at rejection.

## Pre-demo checklist

- Check the seeded local service with `curl -fsS http://127.0.0.1:8000/ready`.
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
   - Open `/genie`. Use `/add D0001 1` followed by `/preview` in evaluation mode.
   - Point out the live SSE tool trace crossing authenticated `/mcp`, then show the approval dialog displaying the authoritative bill summary and expiry (**no raw confirmation ID sent to browser**).
   - Approve once for `≤ ₹2,000`, then show `/orders/[id]` live fulfilment timeline and cancellation window.
4. **High-value second approval (`> ₹2,000`) (60 s)**
   - Start with an empty cart and add six units of `D0001`. Preview and verify that the displayed total exceeds ₹2,000.
   - Click **Approve** once → highlight `additional_confirmation_required` (no order created yet!) → click **Approve high-value order** to place.
5. **Shared group ordering & safety locking (90 s)**
   - Open `/groups` → **Create group order**. Show the fragment invite link (`/groups/join#token=...`, SHA-256 digest stored in DB, clearable/revocable).
   - Join from a second browser context/profile. Highlight that **other participants' exact diet and allergen lists are hidden**, while shared-dish compatibility and generic `blocked_by` checks remain enforced.
   - Attempt a host review/approval; mention `group_cart_locked` and `group_checkout_required` block alternate REST, MCP, and Genie checkout paths from bypassing group revalidation.
6. **External MCP & developer docs (30 s)**
   - Show `/developers` and list the 16 static, closed-schema MCP tools available at `/mcp`.
