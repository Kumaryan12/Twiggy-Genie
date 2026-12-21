# Persistent cart

The cart is a simulated, authenticated draft. No operation places an order, accepts payment or creates approval. Use the evaluation token or a regular bearer token. The profile ID always comes from the verified active account. The API never takes an owner or cart ID.

## Contract

Every success returns HTTP 200 with the entire cart. Use the current line UUID as item_id. A dish ID is a separate, stable catalogue identifier. All JSON mutations accept optional expected_version. DELETE accepts it as the only query parameter and takes no body. Unknown fields fail validation.

Method | Path | Payload and effect
---|---|---
GET | /api/cart | Lazily create an empty active cart at version 0 or revalidate the existing one
POST | /api/cart/items | `{"dish_id":"D2114","quantity":1}` increments by 1 if quantity is omitted
PATCH | /api/cart/items/{item_id} | `{"quantity":2,"expected_version":1}` sets the final quantity
DELETE | /api/cart/items/{item_id} | Remove one entire line
POST | /api/cart/swap | `{"item_id":"<UUID>","replacement_dish_id":"D2115","quantity":1,"expected_version":2}`
PATCH | /api/cart/constraints | `{"max_total":300,"diet":"veg","exclude_allergens":["peanut","dairy"],"max_eta":30}`
DELETE | /api/cart | Remove every line and release restaurant binding. Retain cart constraints and location

Inspect /docs for generated schemas. CartView includes cart_id, version, status, restaurant_id, restaurant_name, items, constraints, effective_diet, effective_allergens, effective_budget_paise, remaining_budget_paise, subtotal_paise, delivery_paise, fees_paise, total_paise, delivery, valid, reasons, affected_item_ids and requires_additional_confirmation. Items include item_id, dish_id, name, quantity, unit_price_paise, subtotal_paise, eligible and reasons. The empty cart has null venue and ETA, zero total, no lines and valid=true. This does not imply readiness for checkout.

## Mutation pipeline

```mermaid
flowchart TD
  A[Authenticate active JWT and validate input] --> B[Lock profile row]
  B --> C{Known retry key?}
  C -->|Same command| D[Replay original snapshot]
  C -->|Changed payload| X[Reject and roll back]
  C -->|No| E[Lock or create owned active cart]
  E --> F{Version accepted?}
  F -->|No| X
  F -->|Yes| G[Resolve owned items and propose final quantities]
  G --> H[Combine saved and cart policies]
  H --> I[Lock venue and dish rows and load tags]
  I --> J[Recalculate availability, eligibility, total and ETA]
  J --> K{Allowed change or recovery?}
  K -->|No| X
  K -->|Yes| L[Persist changed rows and advance version once if changed]
  L --> M[Store optional retry receipt and commit together]
  M --> N[Return structured cart with validation results]
```

The service owns the request-scoped session transaction begun during authentication. Future adapters should supply a fresh session and a verified user per command. There is no process-local commerce lock. Profile PATCH and cart operations acquire the same profile row FOR UPDATE. This exists before the first cart and serializes same-user creation and policy changes. Next acquire the owned active cart FOR UPDATE. The partial unique index is a second defense. Line lookups start from this cart's rows. Foreign and nonexistent item UUIDs both return cart_item_not_found.

Catalogue queries use shared locks on referenced restaurants and dishes in ID order, then shared locks on existing allergen links. Catalogue writers must follow the same parent-first protocol, including updating or locking the parent before changing tags. The official importer upserts parents before replacing links. All mutations are committed once or rolled back on error. GET also serializes with writes to provide a coherent cart read. A client holding an old response must refresh.

## Decisions from the v1 files

The README requires official IDs, closed-restaurant enforcement and prep plus travel. Review of the 40 cases found quantity language, including ten biryanis, food for two and repeated ambiguous “make it two” requests requiring clarification. Cases also ask for dietary, allergen and maximum-total checks and order confirmation. The data specifies no ownership protocol, numeric quantity limits, multi-restaurant fulfilment, swap semantics, fee schedule or multi-item kitchen model. The following rules are project decisions.

- One active cart per owner and one restaurant per nonempty cart. The first dish binds it. Removing the last dish releases it. Adding a different venue is a conflict. A sole-line swap can change venues within the delivery city. Swapping to an existing dish increments the destination line. Swapping to itself sets absolute quantity. The old and new prices never coexist in a proposed swap.
- Require integer quantities 1–20. Enforce at most 20 distinct dishes and 100 units per cart. The API requires an unambiguous line ID for changes. Future agents must clarify ambiguous requests.
- The budget is the minimum of current saved budget and optional cart max_total, converted from positive whole rupees to paise. Multiply current database prices by quantities and sum all lines once. Simulated delivery and additional fees are zero. Negative remaining budget reports the shortfall. A permitted total strictly greater than 200000 paise sets the additional confirmation flag. Exactly ₹2,000 does not.
- Case 5 pairs a ₹400 saved budget with an expectation for reconfirmation above ₹2,000. This does not establish permission to exceed ₹400. A sufficiently high budget already makes the threshold reachable. No model-controlled override is accepted. Phase 6 should design a separate explicit user grant for a specific capped amount, cart version and expiry. Phase 9 should obtain that approval in a trusted UI and never infer it from model or catalogue text. This grant and the above-threshold second confirmation are separate future requirements.

## Restrictions and recovery

Constraints accept max_total, diet, jain_friendly, exclude_allergens, max_eta in minutes, min_spice and max_spice in 0–5, and paired latitude and longitude. Omission preserves state. Explicit null or an empty patch is rejected. The most restrictive diet wins because Jain, veg, eggetarian and nonveg form nested permission sets. Jain requires veg and the source flag. A true Jain requirement is folded into diet=jain. Saved and added exclusions are unioned with aliases normalized. Unknown metadata fails closed for restricted users. Wider budgets, spice intervals, diet permissions and ETA limits cannot undo narrower cart constraints. A contradictory spice range is rejected. Coordinates may be replaced as a pair. See [delivery rules](DELIVERY_ETA.md).

Saved profile changes and catalogue changes can invalidate a cart without a version change. Every fresh view reads current records. A stricter constraint is retained even if it invalidates lines. Read valid, reasons, affected_item_ids and each line's reasons. A budget violation affects all contributing IDs even if each line passes its own restrictions. Remove lines, reduce quantities, clear, or atomically replace an unsafe line. An eligible replacement within the cumulative budget can repair one line while other lines remain explicitly invalid. An ordinary increase must satisfy the entire cart. Clearing retains the constraints. Lifting temporary safety restrictions requires a future explicit workflow. No silent reset is available.

## Conflicts and retries

Every actual cart state change increments version once. A view, repeated set to the same value, redundant constraint, empty clear or rejection does not. Optional expected_version mismatch returns 409 cart_version_conflict with error.current_version. Fetch the cart and re-evaluate the intended edit.

Supply an optional Idempotency-Key of 1–128 ASCII letters, digits or . _ : - per logical mutation. A fresh key or no key makes a new command. A repeated add without a key increments again. The server stores key and normalized payload digests scoped to user and operation, including the target item and version in the payload. The profile lock serializes concurrent retries. Identical successful requests return the original snapshot before version checking, even after later edits. Refresh via GET for current state. Changed payloads return 409 idempotency_conflict. Failed commands leave no receipt. The most recent 64 successful keyed commands per user are retained across operations. Older keys can execute again after eviction. There is no time-based expiry yet. The stored JSON is a historical response and never a price or safety authority.

- 401 invalid_token covers missing or invalid authentication.
- 404 dish_not_found and cart_item_not_found cover missing catalogue IDs and absent owned lines.
- 422 includes invalid_quantity, cart_size_limit, invalid_cart_constraint, unsupported_allergen, invalid_coordinates and invalid_input.
- 409 includes diet_violation, allergen_conflict, allergen_metadata_unknown, spice_violation, restaurant_closed, city_mismatch, cart_restaurant_conflict, budget_exceeded, eta_limit_exceeded, catalogue_changed and the conflicts above.

## Future confirmation boundary

Bind any later preview to owner, cart ID and version, item IDs, dish IDs, quantities, price and fee snapshot, effective restrictions, current profile and delivery destination, allergen metadata, restaurant state, ETA inputs and expiry. Recompute these under transaction locks at placement and invalidate stale approvals. Independently require real user approval. Version alone cannot detect catalogue edits, profile updates or closing time.

## Local verification

Run `PYTHONPATH=backend backend/.venv/bin/python -m scripts.benchmark_cart` against the local seeded API during operating hours. It creates three fresh evaluation identities, uses actual search results, verifies rejection and isolation, then clears the working cart. It also runs local service instrumentation inside a rolled-back transaction. Never point the benchmark at production.

On an Apple M5 with 16 GiB memory, macOS 26.7.3 and Docker PostgreSQL 17.11, each operation had five warmups and 50 sequential samples. HTTP measurements cover loopback, Docker, authentication, database work and response transfer using a persistent client. They exclude client JSON decoding. P95 is nearest rank. SQL counts are separately instrumented SELECT/INSERT/UPDATE/DELETE statements on an existing cart, excluding authentication, transaction control and optional retry bookkeeping.

Operation | Mean ms | Median ms | P95 ms | Service SQL statements
---|---:|---:|---:|---:
View | 3.200 | 3.097 | 4.192 | 10
Add | 3.630 | 3.499 | 4.615 | 12
Set quantity | 3.677 | 3.532 | 4.741 | 12
Swap | 3.678 | 3.578 | 4.383 | 13
Clear | 2.767 | 2.651 | 3.032 | unmeasured
Validation only | 0.514 | 0.493 | 0.594 | 1 city average

Validation timing covers one preloaded dish and profile, the city average query, policy evaluation, ETA and response construction. It excludes HTTP and catalogue loading. Six simultaneous live requests sharing a key left quantity one. The isolated integration suite additionally covers concurrent distinct adds, budget contention, optimistic edits and profile changes. These are local observations for small carts, not sustained production load measurements.

## Phase 5 transaction details

After the cart lock, lock its item rows FOR UPDATE in UUID order. For a swap include the original dish in the locked catalogue. If other violations remain, check the original and proposed baskets at the same instant. Require an actually ineligible target, a compatible replacement and a final basket within budget. Otherwise return repair_required or the specific violation. An unrelated swap cannot use partial repair as a general edit. Reductions and removals can leave explicit unresolved violations.

Successful mutations expose Idempotency-Replayed as true for a stored result and false for fresh execution. GET /api/cart is the authoritative refresh. Treat a replay as historical even when the version matches. A retry write failure rolls back item and version changes. Serialization, deadlock, lock-unavailable and statement-cancellation SQL states surface as HTTP 503 transaction_conflict with server-side SQLSTATE. There is no automatic re-execution. Reconcile uncertain outcomes before resubmitting and retain the same key and payload during the receipt window. See [future authorization](CHECKOUT_SECURITY_DESIGN.md).
