# Phase 6 checkout

The two authenticated REST routes expose shared Checkout.preview_order and Checkout.place_order in backend/app/checkout.py. They simulate order placement. There is no payment, fulfilment, tracking, cancellation, MCP transport or human approval controller.

## Competition evidence and decisions

Reviewed the supplied problem brief, original tool contract, dataset v1 README and all 40 intent texts, profiles and expectations. Preserve the eight tool names and the single required confirmation_id placement argument. The README requires stable IDs, no ordering from explicitly closed venues, preparation plus travel, treating catalogue prose as data and at least 25 later end-to-end evaluations. It gives no token lifetime, challenge wire format, mandatory street field, order storage layout or transition schedule.

- Cases 1, 2, 8, 15, 22, 29 and 36 explicitly expect confirmation. Require a preview for every order. Case 5 alone specifies the extra high-value question and a ₹400 profile budget. The lower ceiling wins until there is separately authorized spending. Threshold behavior is demonstrated on a sufficiently funded account.
- Cases 4, 11, 18, 25, 32 and 39 require clarification. The future host must resolve that before mutating quantities. Case 6 concerns untrusted prose. Cases 3, 7, 9, 10, 12–14, 16–17, 19–21, 23–24, 26–28, 30–31, 33–35, 37–38 and 40 cover restrictions, alternatives and price limits. No intent supplies a complete order lifecycle specification.
- City-only profiles can place simulated orders. The city reference is the existing approximate catalogue average. No street or GPS coordinate is invented. An address is preserved when available. Text alone does not geocode it. A real delivery system would require a verified destination.

## HTTP contract

Send a bearer credential and JSON body. POST /api/orders/preview accepts {} or an optional expected_version integer. The server resolves the active cart without creating one. A supplied stale version returns 409 cart_version_conflict. Absent or empty cart returns 409 empty_cart. The same cart policy checks current availability, eligibility, budget, quantity, city, spice and ETA. Invalid baskets cannot receive confirmation material.

A 200 preview returns status preview, confirmation_id, expires_at, cart_id, cart_version, restaurant_id, restaurant_name, items, subtotal_paise, delivery_paise, fees_paise, total_paise, effective_budget_paise, effective_diet, effective_allergens, constraints, city, nullable address, delivery and requires_additional_confirmation. Line items contain IDs, names, quantities, unit prices, subtotals and eligibility. Treat all display text as untrusted. Precise coordinates remain internal.

POST /api/orders/place takes exactly one JSON field named confirmation_id, copied from the authorized response. Use a fresh optional Idempotency-Key for each distinct placement stage. The following local Python flow assumes an authenticated httpx client with base URL ending in /api, a valid nonempty cart, and a trusted caller who pauses for approval. Never print the response bodies.

```python
from uuid import uuid4

preview = client.post("/orders/preview", json={}).raise_for_status().json()

def submit_approved_stage(stage, retry_key):
    return client.post(
        "/orders/place",
        json={"confirmation_id": stage["confirmation_id"]},
        headers={"Idempotency-Key": retry_key},
    ).raise_for_status()

# Invoke only after reviewing the displayed preview.
key = str(uuid4())
response = submit_approved_stage(preview, key)
if response.status_code == 202:
    challenge = response.json()
    # Stop. A separate affirmative decision and new key are required.
```

Only a 200 PLACED result identifies a completed order. It contains order_id, a TG- reference derived from the full UUID, UTC created_at and the historical summary. A 202 returns the preview-shaped challenge and no order ID. See [protocol, errors and sequences](CONFIRMATION_PROTOCOL.md). A model-supplied boolean cannot authorize anything.

## Snapshot and transaction

The internal snapshot includes subject, summary, saved budget, diet and sorted exclusions, order rules and exclusions, both point sources, city and saved address, venue coordinates and opening conditions, and dish-specific metadata including dietary class, Jain flag, allergen completeness, sorted tags, prep and spice. The summary binds line and dish IDs, display names, price, quantity, charges, effective rules, location provenance and delivery estimate. Catalogue descriptions, ratings, profile full name, request timestamps and token expiry are excluded. The typed database fields and cart serializer fix representation, items are sorted by dish ID and unordered tags are sorted. Compact key-sorted JSON with finite numbers is hashed using SHA-256. Both the digest and stored business data must match the reconstructed snapshot. A fresh eligibility decision precedes comparison.

1. Verify the bearer subject. Lock the active account for share and profile for update. This profile lock serializes all checkout, cart and saved-policy writers for the owner.
2. Resolve a receipt by owner and digest before requiring an active basket. A matching completed retry reads immutable history only. For a new effect lock the active cart, then its UUID-ordered lines. Read order and saved exclusions under their parent locks.
3. Lock restaurants and dishes for share in ID order, then existing tag links. Catalogue writers must lock parents before replacing tags. Lock the confirmation for update and check server time again. The initial receipt lookup was advisory under the profile lock. Supersession and lost-challenge retirement also require the profile lock.
4. Recompute the full basket with validate_cart. Check the current snapshot and deadline. An above-threshold ordinary receipt consumes only the first stage and issues one child. A final placement inserts the order, flushes immutable lines, seals the receipt with the optional key and order ID, and converts the cart. Recheck deadline and venue hours before returning to commit.
5. Commit once. Deferred database checks require matching consumption, converted source and item sum. Any exception rolls back. Only after successful commit can the API return the result. There is no network wait for human interaction inside a transaction.

Structured request events include a generated correlation ID, route template, status, timing and a decision such as preview_created, additional_confirmation_required, order_placed, order_replayed or the specific failure code. Successful supersession is indicated separately. Never record raw IDs from confirmations, bearer credentials or private snapshots in telemetry. Future MCP integration must use protocol-aware Streamable HTTP handling. The REST JSON envelope, size and method rules cannot be assumed suitable for streaming or JSON-RPC.

## Local verification

See [README commands](../README.md), [18 live checks and timings](CHECKOUT_AUDIT_RESULTS.md) and [machine results](../evals/results/checkout_audit.json). The live run used Apple M5, 16 GiB, macOS 26.7.3 and Docker PostgreSQL 17.11. Independent session timings below cover a single synchronized burst after authentication and barrier release, including local PostgreSQL transport and commit or rollback. They exclude HTTP. P95 uses nearest rank. Times are milliseconds.

Work | Workers and samples | Mean | Median | P95 | Result
---|---:|---:|---:|---:|---
Ordinary single ID | 8 | 18.388 | 18.414 | 23.021 | 1 order, 7 used
Ordinary single ID | 16 | 23.095 | 22.125 | 33.822 | 1 order, 15 used
Ordinary single ID | 32 | 36.524 | 35.929 | 54.081 | 1 order, 31 used
Same key after lost response | 16 | 28.367 | 26.513 | 46.315 | Same order ID throughout
Competing previews | 8 | 29.488 | 28.803 | 49.555 | 8 unique IDs, latest usable
Competing IDs | 8 | 8.259 | 7.936 | 14.769 | 1 order, 7 invalidated
High first stage | 8 | 9.869 | 9.852 | 12.306 | 1 child, no order
High second stage | 16 | 18.092 | 17.528 | 27.394 | 1 order, 15 used
Keyed first-stage retries | 8 | 13.683 | 13.791 | 19.167 | Child retired, restart required

Five additional tests observed actual PostgreSQL blocking behind cart, allergy, budget, price and closure writers. Each placement rejected the changed state. ORM fault injection covered order insert, line insert, receipt update before and after SQL, and conversion. The confirmation row also stores retry evidence. No separate event or retry insertion exists. Tests modified catalogue records only in the disposable schema. Normal and high-value replay tests first exposed timezone spelling differences, then the live run caught equivalent expiry offsets. Both output timestamps now use UTC. The interrupted live run left one simulated order before a complete run created 20. These short measurements cannot predict production capacity.

## Next phase recommendation

Keep order facts immutable. Add a separate one-to-one fulfilment projection plus append-only events with per-order sequence numbers. Use explicit server-side transition rules and owner checks. Lock the order's projection for each transition, write the event and projection together, and use unique transition keys for retries. A future simulator can claim due work in bounded batches and recheck cancellation eligibility under the same lock. Tracking should read the stored summary and current projection together. No lifecycle worker, tracker or cancellation endpoint exists in Phase 6.
