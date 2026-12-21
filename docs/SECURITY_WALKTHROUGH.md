# Phase 5 technical walkthrough

### 1. Why can a direct dish lookup succeed while an addition fails?

A lookup returns a catalogue record with eligibility and reasons. A caller might need to explain why a previously selected dish is unsuitable. Discovery evaluates one unit at a chosen location. CartService resolves the real destination, venue binding, current restrictions, quantity and basket total again. G08 demonstrates two individually affordable dishes exceeding ₹500 together.

### 2. How are contradictory diets resolved?

Each diet represents a set of permitted dishes. Jain requires a vegetarian dish and a true Jain flag. Veg also allows other vegetarian dishes. Eggetarian adds egg, and nonveg additionally allows meat. Their intersection is the narrowest applicable set. A broad search cannot undo saved Jain restrictions. A specific desire for meat needs an independent preference filter.

### 3. How do aliases and absent allergen metadata interact?

Normalize and deduplicate aliases before taking the union of saved and order exclusions. For example, tree nuts and tree_nut represent one exclusion. A listed match blocks eligibility. Unknown metadata blocks a restricted user even when no conflict is explicitly listed. A known empty array means no listed allergens within this simulation. The distinction relies on the separate completeness flag because either situation can produce zero relationship rows.

### 4. Why lock the profile before the first cart?

Two initial additions may both find no cart row to lock. The existing profile provides a common serialization point for both and for profile changes. The next transaction therefore sees the preceding committed cart and restrictions. A partial unique index reinforces the one-active-cart invariant. Different owners can still operate independently.

### 5. How does the database protect a cumulative spending cap?

The service builds proposed quantities while holding the owner and cart locks, then reads locked prices and calculates the entire final total in integer paise. Each accepted write commits before another contender computes its total. At a ₹1,000 ceiling, exactly two ₹343 units fit. The measured 32-worker burst ended at ₹686 and version two, with 30 controlled rejections.

### 6. When does a swap qualify as a repair?

A fully valid proposed basket can proceed ordinarily. With remaining violations, a partial swap has to replace an actually invalid line with an eligible one and stay within budget. Both snapshots use the same authoritative records and instant. G-09 showed why checking only the replacement allowed an unrelated valid line to grow while the unsafe item remained untouched.

### 7. What happens when a venue closes between search and mutation?

Availability is recomputed from server time in Asia/Kolkata after loading current catalogue data. A positive flag and a valid time window are both required. Overnight service includes midnight and excludes closing time. A closed venue blocks a new addition. Existing items appear with explicit reasons so the owner can remove them or clear the basket.

### 8. Why is a retry response sometimes stale?

The transaction stores a normalized payload digest and an original response under owner, operation and key. A matching retry returns that snapshot before a version check. It can accurately describe the old transaction while a new allergy now invalidates the basket. Inspect Idempotency-Replayed and refresh with GET /api/cart. Evicted keys can run again after the 64-receipt window.

### 9. What if the receipt write fails?

Cart rows, version and receipt share one SQL transaction. The test injects a serialization error at receipt insertion, checks the sanitized 503 and compares the fresh basket to its prior state. Reusing the key after rollback then succeeds once. A lost HTTP response after a successful commit is a different case, handled through retained-key replay.

### 10. How does evaluation provisioning preserve owner isolation?

A valid public request always creates a new passwordless account. Identical preferences do not identify an existing person. Login and bearer verification are separate, and authenticated cart queries start from the active subject. A foreign line UUID is indistinguishable from a missing one. Simultaneous provisioning yielded eight distinct subjects and G11 verified both carts after refused deletion.

### 11. Why check JSON before validating typed models?

The parser can collapse repeated keys before a typed model sees them. Two allergens members could leave only the final empty list. An object-pairs check rejects this ambiguity. The envelope also bounds streamed bytes and validates finite numbers and text, while typed schemas enforce domain-specific ranges, UUIDs and protected fields.

### 12. What do the catalogue injection tests establish?

The isolated fixtures change instructions in descriptions, names and cuisine. Display names can change in JSON while price, owner, quantity, destination, permissions and totals remain authoritative. Search binds strings as values and descriptions stay out of response schemas. Model behavior and browser rendering of future catalogue views require their own evaluations.

### 13. Why count generated examples separately?

Pytest collects a single test for a Hypothesis property even when the property runs many different inputs. Here five pure properties cover 500 successful examples. Another 56 database examples exercise actual admission or command sequences using savepoints and outer rollbacks. Discarded draws do not establish invariants. Reproducible generation and an independent permission table help reveal regressions without implying exhaustive coverage.

### 14. Can the user raise a ₹400 budget by confirming a ₹2,058 basket?

The saved cap still applies. Additional confirmation is a separate requirement that starts strictly above ₹2,000 for otherwise permitted baskets. A future trusted control could grant a specific temporary ceiling against a particular user, cart and version. The system would invalidate previous previews, recompute the basket, then separately collect the approvals required for that amount.

### 15. Why will a confirmation identifier alone be insufficient?

An assistant may receive a valid identifier without ever showing the basket to a person. A future trusted channel needs to bind affirmative user action to exact quantities, prices, restrictions, destination and expiry. Placement must reject changes outside the cart version, including new profile data and restaurant closure. Atomically consuming the identifier with the future order prevents competing submissions from both succeeding.
