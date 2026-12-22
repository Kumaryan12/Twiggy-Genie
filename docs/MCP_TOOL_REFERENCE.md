# MCP tool reference

Use `tools/list` for machine-readable schemas. Inputs are closed JSON objects. Use JSON numbers and booleans, never strings containing those values. Omit unused optional fields. All ownership comes from the bearer. No tool accepts owner IDs, delivery address text, administrative status, a price, an approval flag or a spending override.

## Shared arguments

**Filters** are optional and temporary. They never modify the cart.

| Names | Type and meaning |
|---|---|
| city, q, cuisine | Trimmed 1–120 character strings. Search defaults to profile city, ID lookups to restaurant city. Literal name substring and exact cuisine, case insensitive. |
| max_price, max_total | Whole INR integers 1–21,474,836, inclusive unit price and estimated single-unit total. Saved and order budgets still apply. |
| min_restaurant_rating, min_dish_rating | Numbers 0–5, default 0. |
| min_spice, max_spice | Integers 0–5 inclusive, ordered, default full range. |
| max_eta | Positive integer minutes including preparation. |
| diet, jain_friendly | veg, jain, eggetarian or nonveg. Boolean Jain requirement defaults false. Requested diet intersects profile and order rules. |
| exclude_allergens | Up to 32 strings of up to 50 characters. Canonical dairy, gluten, soy, peanut, tree_nut, egg and shellfish. Exclusions accumulate. Unknown metadata blocks restricted users. |
| latitude, longitude | Paired numeric degrees within ±90 and ±180. Location source is explicit_coordinates, profile_coordinates or city_reference. All ETAs approximate. |
| sort | rating (default), price or fastest. |
| page, page_size | Integers 1–1000 and 1–50, default 1 and 20. |
| availability | open (default) or all to include closed entries marked ineligible. |

**Write options** are optional `expected_version` (integer 0 through 2⁶³−1) and `idempotency_key` (1–128 ASCII letters, digits, dot, underscore, colon or hyphen). Dish IDs are D and four digits. Restaurant IDs are R and three digits. Item and order IDs are UUID strings. Quantities are integers 1–20. Cart limits are 20 distinct lines and 100 units. Returned monetary amounts are integer paise.

## Required tools

| Name | Required | Optional | Behavior and result |
|---|---|---|---|
| search_restaurants | none | Filters | One qualifying restaurant and dish pair per venue. All hard filters apply to that dish. Page metadata includes location source and effective cap. |
| get_menu | restaurant_id | Filters | Selected restaurant and compatible paged dishes. An empty page grants no ordering permission. |
| add_to_cart | dish_id | quantity (default 1), write options | Increment or create, infer restaurant from dish, enforce single venue, validate current cart, return CartView. |
| view_cart | none | none | Return live CartView. Can initialize persistent empty version 0. |
| preview_order | none | expected_version | Revalidate, supersede outstanding confirmations on success and issue Preview. No order created. |
| place_order | confirmation_id (1–128 characters) | idempotency_key | Accept only a valid owned current preview or child. Return Placed or a continuation Preview. |
| track_order | order_id | none | Reconcile due events under lock and return Tracking. |
| cancel_order | order_id | reason (trimmed 1–240 characters without control characters) | Reconcile first. Cancel through ACCEPTED. Return Tracking, including on repeat. Late calls return cancellation_closed. No refunds. |

## Supporting tools

| Name | Required | Optional | Why it exists |
|---|---|---|---|
| get_dish | dish_id | Filters | Recheck one match, including explicit ineligibility reasons. Paging and sorting have no effect on a single result. |
| update_cart_item | item_id, quantity | write options | Set absolute quantity for corrections. |
| remove_cart_item | item_id | write options | Remove a line, including a newly incompatible one. |
| swap_cart_item | item_id, replacement_dish_id, quantity | write options | Replace atomically. If the replacement already exists, add the requested units to it. |
| clear_cart | none | write options | Remove all lines while retaining order restrictions. |
| update_cart_constraints | At least one non-null constraint | write options | Persist diet, jain_friendly, exclude_allergens, max_total, max_eta (≤2,147,483,647), min_spice, max_spice or paired latitude and longitude. Same units as filters. Tighten health and spending limits. Explicit coordinates can replace the existing pair. |
| list_orders | none | page (1–10000), page_size (1–50) | Recover lost references. Defaults 1 and 10, newest first, purchase and reconciled fulfilment with has_more. |

All five supporting cart writes return CartView. Persist user-declared order restrictions **before** searching or adding. Inspect the resulting cart and use its version for the next call. These are separate transactions. Restrictions survive a failed add and can make existing lines invalid. Repair those lines before checkout. Discovery never implies that a cumulative basket will fit.

## Output and recovery

Read structuredContent and use the JSON text block as a compatibility fallback. Both carry the same object and require equal privacy. Example projections omit private fields.

```json
[
  {"outcome":"success","version":1,"total_paise":34300,"valid":true,"replayed":false},
  {"outcome":"error","error":{"code":"budget_exceeded"}},
  {"outcome":"preview","order_created":false,"confirmation_id":"<private>"},
  {"outcome":"additional_confirmation_required","order_created":false,"confirmation_id":"<private child>"},
  {"outcome":"PLACED","status":"PLACED","order_created":true,"order_id":"<uuid>","reference":"<reference>","replayed":false},
  {"outcome":"PLACED","status":"PLACED","order_created":false,"replayed":true}
]
```

- Discovery returns restaurant and dish identifiers, names, cuisine, ratings, availability, price, veg type, Jain flag, listed tags and metadata status, spice, delivery, eligibility and reasons. Descriptions are excluded.
- CartView includes cart_id, version, restaurant, item IDs, dish IDs, quantities, unit and line amounts, subtotal, delivery, fees, total, effective and remaining budget, restrictions, delivery, valid, reasons, affected_item_ids and requires_additional_confirmation.
- Preview and Placed include the source cart_id and cart_version, itemized purchase, effective rules, delivery city, address when available, estimate and totals. Preview adds confirmation_id and expires_at. Placed adds order_id, reference and created_at. The original receipt remains PLACED.
- Tracking includes order and restaurant identifiers, names or reference, placed_at, status, version, timeline, original_eta_minutes, estimated_completion_at, remaining_simulated_seconds, remaining_wall_seconds, simulation_speed, accelerated, simulated, can_cancel, cancelled_at and terminal.

Protocol failures are separate from tool errors. Unknown tool gives JSON-RPC −32602. Invalid arguments give isError true with invalid_input or confirmation_required. Domain errors preserve codes and safe details such as current_version, current_status or next_action. On cart_version_conflict refresh the cart. On diet_violation, allergen_conflict, restaurant_closed or budget_exceeded change the selection. On stale, expired, invalidated or lost confirmations review the cart and obtain fresh approval. Foreign resources appear missing. On internal_error or transport uncertainty reconcile first. Never blindly retry an increment or an approval action.

Cart retries are keyed per user and operation, with the latest 64 receipts per user. Matching retries can return historical snapshots. Use view_cart for current state. A conflicting payload gives idempotency_conflict. Placement retry receipts are durable. A matching final key and confirmation return the original order with replayed true. A consumed token without that match fails. A repeated keyed first-stage challenge cannot recover the private child and can retire it. Re-preview and restart approval. Repeating cancellation returns existing cancelled state. The replay flag identifies stored cart and checkout receipts only.

Only discovery is annotated read-only. View can initialize a cart. Tracking and history can advance state. Preview replaces confirmations. Placement can consume a cart. Cancellation, absolute updates, deletion and clearing have idempotent effects. An unkeyed increment does not. All tools target this closed simulation. Annotations never confer permission.

## Phase 13 optional capabilities

The catalogue now lists 16 tools. The eight mandatory names and required arguments are preserved. `search_restaurants` accepts optional `personalized`, `venue_name` and `dish_name`. Personalization requires opt-in. `venue_name` resolves within the active city and reports exact, missing, ambiguous or closed. `dish_name` can report verified excluded allergens, unknown metadata or a named dish found only outside the active city. Result values contain no private purchase data.

`reorder_last` accepts `expected_cart_id`, `expected_version`, optional `dish_name` and the standard mutation idempotency key. It stages the latest delivered basket or a uniquely repeated matching dish for an opted-in owner. The cart must be empty. Current restrictions, price and availability are validated before commit. This tool does not place an order or issue a confirmation. Call `preview_order` afterward and use the normal confirmation contract. The Genie model has no reorder tool proposal.
