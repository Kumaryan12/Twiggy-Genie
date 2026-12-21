# Phase 6 proposal only

There is no checkout endpoint, approval record, order or override in Phase 5. Preserve the published eight-tool interface and its required confirmation identifier. Do not require a new argument to carry model claims of consent.

## Preview

Authenticate an active account and resolve the owned active cart. Lock and freshly validate authoritative data using the cart protocol. Reject empty, invalid, closed, over-budget or undeliverable baskets. Present exact line IDs, quantities, unit prices, fees, total, venue, delivery context, estimated time, restrictions and expiry through a trusted surface. Include the separate above-₹2,000 warning when applicable.

Generate an opaque, unpredictable identifier from a cryptographically secure random source, for example 32 random bytes. Store only its digest and a short server-enforced expiry with an unused state. Bind it to the subject, active cart ID and version, canonical line and price snapshot, charges, profile revision, effective restrictions, applicable spending authorization, venue and delivery context. Bind relevant policy or catalogue revisions and compare current availability separately. A profile edit, price change or clock crossing closing time need never increment the cart version.

## Evidence of intent

The identifier selects a preview. An assistant seeing that identifier establishes no human intent. Genie must present the exact snapshot outside model-controlled output and record an authenticated affirmative action against it. Require a second distinct user approval strictly above 200000 paise. Denial, expiry, material edits or revoked grants invalidate pending approvals. A trusted external client can mediate equivalent evidence or direct the user to an independent channel. Without one the server can verify only the caller and snapshot. Treat real approval as unproven and withhold irreversible execution where required. Keep evidence server-side and preserve evaluator request shapes. Resolve any evaluator assumptions about simulated approval before release.

## Later permission changes

- Keep saved diet and allergens editable only via deliberate authenticated profile controls. Never delegate general profile edits to a model. A new order never alters saved policy.
- Tightening can use ordinary cart commands. Removing a temporary allergy or broadening diet requires explicit review of the named change. Saved restrictions continue to apply. Reset temporary settings only on a trusted new-order action that retires the old cart and its previews. Clear alone preserves them.
- A trusted preference control may authorize a precise ETA or spice adjustment, such as 15 more minutes. Update only the selected field after comparing its prior value. Changes to location require a fresh delivery calculation. Never bundle safety changes with preferences.
- Case 5's ₹400 profile cap remains binding. A ₹2,000 warning cannot raise it. A later deliberate spending decision must name the ceiling being changed, old and maximum new amount, subject, cart, version, purpose, expiry and single-use scope. Require separate user approval for each binding ceiling or retain the lower one. A model argument alone grants nothing. Apply the grant atomically, invalidate previews and recompute. A permitted ₹2,058 total still requires extra approval.

## Placement transaction and acceptance tests

Reauthenticate. In one bounded transaction lock profile, active cart, items and authoritative catalogue as today, then the scoped preview and approval rows in a consistent order across writers. Reject unknown or foreign identifiers without revealing other accounts. Check expiry, non-consumption, exact bindings and approval evidence under lock. Recompute with server time immediately before committing. Reject replacement carts, changed versions, prices, quantities, profile, restrictions, location, unavailable venues, empty or invalid baskets. Require a new preview after any material change.

Conditionally consume exactly one unused, unexpired record and create one order in the same transaction. Enforce uniqueness per confirmation and prevent competing previews from placing the same active cart twice by transitioning the cart atomically. Roll back both effects on failure. Never hold database locks during human interaction. Test two simultaneous submissions, two competing previews, failure after consumption, replays, foreign accounts, expiration, changed state, missing second approval and a model falsely claiming consent. Design order retry semantics separately from the cart's 64 receipts.
