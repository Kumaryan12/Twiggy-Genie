# Discovery guardrails

## Identity and eligibility

Discovery uses the verified, active JWT subject. One query reads the profile, active cart rules and both sets of exclusions. Requests cannot set another account ID. Apply both saved and requested diets to each dish using the existing policy. A broader request cannot remove a narrower saved policy. Jain requires both veg and the Jain flag. Eggetarian permits veg and egg. Nonveg permits all three source categories. An additional Jain request narrows every diet.

Union canonical requested exclusions with saved and current-order ones. Repeat exclude_allergens for multiple tags. Aliases are normalized and unknown tags fail validation. Reject a conflicting tag regardless of price or rating. Unknown metadata is represented by null and allergens_known=false. It fails closed for any restricted user. The 875 explicit empty arrays describe no listed allergens in this simulation. They provide no real-world guarantee.

A direct dish lookup may expose an ineligible catalogue record. Callers must inspect eligible and reasons. Possible reasons include profile_restriction, diet_restriction, over_budget, eta_exceeded, closed and filter_mismatch. Full incompatible menus are intentionally unavailable.

## Time

Use a single server instant converted to Asia/Kolkata. Tests inject that instant through a dependency. A client cannot set the clock. Explicit is_open=false blocks all hours, including the nine flagged closed venues. For start earlier than end use start <= now < end. For overnight windows use now >= start OR now < end. Thus 18:00–02:00 includes midnight and excludes 02:00. There are 108 daytime and 12 overnight records. No equal-hour convention is supplied. Missing, malformed or equal hours are treated as unavailable. Availability describes the current instant, without a future closing-time buffer.

## Catalogue trust boundary

Descriptions remain in PostgreSQL and are omitted from discovery queries and response models. Search and ranking never parse prose. Names and categories are untrusted strings even though they are allowed for display. Render as escaped text and pass structured fields to future tools. Never interpolate catalogue text into trusted instructions, authorize actions from returned content or execute it.

Regression tests change descriptions on R007, R023, R041, R058, R077, R096, R111, R118 and a separate ordinary restaurant inside rolled-back transactions. The tests compare the complete search and menu responses and check that descriptions are not searchable. No phrase blacklist is required.

Cart and checkout services must resolve authoritative IDs and recheck current ownership, allergies, diet, prices, budget, availability and approval independently. Discovery results and model statements grant no permission to mutate state.

## Phase 4 cart enforcement

CartService resolves the verified user's active cart and validates current catalogue prices, tags, availability, delivery city, cumulative total and ETA under database locks. Neither discovery eligibility nor an earlier retry response is an authorization. All temporary restrictions survive ordinary edits and clear. Fresh reads disclose invalid lines without deleting them. See [cart recovery and locking](CART.md).

The cart tests replace all eight flagged descriptions and one independent description inside isolated PostgreSQL transactions. Structured responses and authoritative quantities and prices remain unchanged. Names are untrusted display strings. Phase 6 extends these fixtures to checkout.

## Phase 5 consistency

Nonveg grants permission to eat all supported categories. A request specifically for meat needs a separate future selection filter. Jain needs both an explicit true flag and a veg classification. Missing or invalid source types grant no dietary permission. Canonical exclusions are dairy, egg, gluten, peanut, shellfish, soy and tree_nut. Normalize case, spaces, hyphens and aliases peanuts, eggs and tree nuts before deduplication. Unsupported inputs fail validation. Malformed tag lists fail compatibility. A null list remains unknown even for a user with no exclusions.

Active restrictions also narrow discovery after clear. Search and menus need a single witness matching the combined diet, exclusions, spice, time and price rules. Direct detail can explain a rejection. Discovery uses one unit and an optional exploratory location. Only the cart checks combined cost, restaurant binding, destination city and slowest preparation. A discovery filter alone never edits a cart. See [traceability](SECURITY_TRACEABILITY.md) for verified boundaries.

## Phase 6 checkout

Preview and placement revalidate the whole cart after locks. No successful preview overrides an expired window, changed active cart, fresh policy violation or mismatched snapshot. Additional confirmation starts strictly above 200000 paise and never increases spending permission. A 202 challenge creates no order. Only the signed-in owner can use the continuation. Server stages do not prove human intent. See [confirmation protocol](CONFIRMATION_PROTOCOL.md).

## MCP guardrails

A discovery filter narrows one response. Persist additional order restrictions with update_cart_constraints before adding and verify the returned cart. A later mutation can fail independently. Always re-read current state after a replay. The [MCP tests](../backend/tests/test_mcp.py) cover untrusted names and descriptions, forced actions, conflicting restrictions, ownership and races. Model behavior remains unevaluated.
