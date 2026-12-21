# Checkout technical walkthrough

### 1. What prevents a caller from ordering without a preview?

The only placement input is a required confirmation_id. The adapter rejects missing arguments and the service independently requires a matching digest owned by the authenticated account. A syntactically valid random value or another user's value returns the same 404. Supplying a cart ID, price or approval flag fails schema validation.

### 2. Why store two different digests?

The token digest locates an authorization record without saving its reusable bearer value. The business digest detects differences in the canonical transaction. Only the first is derived from random bytes. Neither digest determines eligibility. The service also compares the complete snapshot and reruns current policy.

### 3. How do repeated previews interact?

A profile lock serializes preview writers. Each successful issuance retires the older outstanding authorization, including an additional-stage child. A partial unique index enforces one outstanding record per owner. In the eight-preview race all eight calls received distinct values, and only the last committed preview could place an order.

### 4. Why is a cart version insufficient?

A price change, new allergy, changed address or restaurant closure may leave the version untouched. The service checks the version first, then reloads locked catalogue inputs, saved policy and temporary rules. A policy rejection takes precedence over a generic snapshot mismatch. A harmless full-name change leaves the purchase unchanged.

### 5. How is a stable snapshot produced?

Items follow dish ID order, exclusions and tags are sorted and JSON keys are sorted before hashing. The payload includes charges, unit prices, quantities, location provenance, prep times, venue hours and eligibility metadata. Timestamps for issuance and expiry remain separate. Descriptions never participate. Changing the displayed dish name requires another preview.

### 6. What does city-only delivery mean?

The existing ETA logic uses explicit coordinates, saved coordinates or the restaurant-based city reference. The last option is an approximation for simulation. An absent street stays null, and no approximate point becomes a saved user coordinate. A changed city incompatible with the venue prevents placement.

### 7. What happens at the exact deadline?

The server compares aware timestamps using an exclusive upper bound. A default preview is usable at 299 seconds and rejected at 300. The deadline is checked again after lock waits and after the final writes before commit. The child receives the same deadline even if it is issued only one second before expiry.

### 8. Where does the extra stage start?

Real PostgreSQL fixtures exercised totals of 199999, 200000 and 200001 paise. Only the last required a challenge. A seeded basket with six ₹343 units costs ₹2,058. Its first placement consumes the parent and returns HTTP 202. No order exists until the owner presents the child against unchanged valid state.

### 9. What if the challenge response disappears?

The raw child secret cannot be recovered from a digest. Retrying the parent with the same original key invalidates its remaining child and directs the caller back to preview. Concurrent retries cannot mint multiple children. A completed order remains intact if an old parent is retried later. The trusted host must restart approval when the challenge is lost.

### 10. What if the final placement response disappears?

Keep the confirmation and placement key until the outcome is known. An identical retry matches the consumed owner-scoped receipt and reconstructs the order from frozen data. Read Idempotency-Replayed to identify it. A different confirmation under the same key conflicts. Unkeyed reuse fails. Source-cart uniqueness remains independent of retry support.

### 11. Why can thirty-two callers create only one order?

They contend on the same profile row. The first valid writer locks the basket and catalogue, seals the receipt and converts the cart before releasing its locks. Later calls find the consumed receipt. The database also enforces one order per cart. With no key the measured burst yielded one success and 31 already-used responses.

### 12. What if only part of the order is written?

Intermediate flushes allow constraints and generated IDs to be used inside one transaction. They commit nothing by themselves. The test suite injected failures during order, item, receipt and conversion writes. Each failure left the original cart active and the authorization unused. Deferred checks additionally reject inconsistent commits.

### 13. How is history protected after prices or restrictions change?

The order freezes the full checkout snapshot. Its item rows store original labels, quantities, amounts and safety metadata. PostgreSQL rejects updates or deletion of order history and blocks new lines after sealing. Later catalogue or profile edits cannot affect a receipt replay. A future tracking view should join this history to separate fulfilment state.

### 14. Can a model authorize a ₹2,100 purchase under a ₹400 cap?

The backend enforces the lower saved or temporary cap before preview and at each placement stage. The threshold adds a step and grants no spending authority. No override exists. General profile mutation must be kept outside future model capabilities. A trusted user channel would need to authorize an exact, time-bound exception and require a fresh preview.

### 15. Do two server calls prove that a person approved twice?

No. A caller holding the bearer and both returned IDs can perform both stages. The future Genie controller must display each exact summary, capture a separate affirmative action outside generated text, bind it to that stage and invalidate it on edits or expiry. External hosts need equivalent mediation. The isolated catalogue tests establish deterministic backend behavior only.
