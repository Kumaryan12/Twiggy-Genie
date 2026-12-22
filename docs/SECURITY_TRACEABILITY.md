# Competition security traceability

Paths are relative to backend/app and backend/tests. Test references below passed locally unless explicitly pending. Status describes only the named control.

ID | Threat or failure | Implementation and source | Automated evidence and observed result | Status | Limit
---|---|---|---|---|---
M1 transport | Host, origin, duplicate arguments or session confusion | mcp_server.py ProtocolBoundary and EvaluationVerifier | test_mcp.test_envelope, test_authentication and live checks 1–5, 37 | Implemented and verified | Local pre-issued JWT only
M2 tools | Model supplies owner, price, address or status | mcp_tools.py TOOLS and execute | test_unsupported_authority and test_policy_and_isolation | Implemented and verified | Trusted host still controls coordinate changes
M3 retries | Lost response or racing confirmation | CartService and Checkout via dispatch | test_cart_races, test_place_race_and_progression, test_challenge_race and live check 3 | Implemented and verified | Cart receipts bounded
M5 traces | Disclosure via tool logs | mcp_tools.py call_tool | test_redacted_internal_error_and_trace | Implemented and verified | External clients must protect their own history
M1 | Forged or cross-user access | security.py authenticate, routes.py update and evaluation, cart_service.py _active | test_api.test_bearer, test_cart.test_isolation, security/test_contracts.test_assignment and test_provision passed, G11 returned 404 | Implemented and verified | No distributed revocation
M2 hours | Old eligibility at closure | delivery.py available and cart.py validate_cart | test_delivery.test_hours, test_cart.test_after_discovery_closure passed, G03 refused | Implemented and verified | Server instant only
M2 money and ETA | Client prices, changed prep, incorrect sum | delivery.py estimate and quote, cart.py cart_eta and totals | test_cart.test_catalogue_change, test_eta and security/test_properties.test_money passed, G05 charged 34300 paise | Implemented and verified | Simulated travel and zero fees
M2 tracking | Other owners see private events or details | orders.py OrderService._locked and track_order | checkout/test_tracking.test_isolation and L13 passed | Implemented and verified | UUID path and bearer required
M2 cancellation | Race against preparation or duplicate cancel | orders.py cancel_order and fulfilment.py reconcile_order | checkout/test_tracking.test_cutoff, checkout/test_simulator.test_race and L11–14 passed | Implemented and verified | Local cutoff policy and no real refunds
M2 simulation | Missing, duplicate or resumed terminal events | fulfilment.py initialize and reconcile_due_orders, d74e1f9027b1 triggers | checkout/test_fulfilment.test_backfill and live restart L07–09 passed | Implemented and verified | Requires reliable clocks and a writable database
M3 | Missing, stale, foreign or duplicate confirmation | checkout.py Checkout._resolve and _place, models.py Confirmation and Order | checkout/test_protocol.test_protocol, test_expiry and checkout/test_races.test_single_winner passed. Live C05–13 | Implemented and verified | Shared checkout also exercised by MCP tests and live checks 18–27, 34–36
M4 | Model invents consent | genie/approval.py, genie/store.py, genie_api.py, web/app/genie | test_genie.test_decision_boundary, test_high, test_concurrent_decisions, test_lost_receipt and genie.spec.ts | Implemented and verified locally | Bearer possession can impersonate the user
M1 context | Conversation theft or duplicate messages | genie/store.py owned, reserve and start | test_history, test_concurrent_turns, test_dedup, test_origin_auth | Implemented and verified locally | One active lease per account
M5 preferences | Hidden cap increase or health relaxation | genie/policy.py and cart_service.py _authorized_change | test_restrictions, test_no_budget_grant and test_changed_preference_and_rejection | Implemented and verified locally | Saved cap remains binding
M5 agent | Malicious proposed tool from catalogue data | genie/graph.py execute and genie/client.py registry | test_adversarial_menu and test_disallowed | Controller verified with mocks | Two early live cases. General resistance remains unmeasured
M5 diet | Saved or order diet weakened | policy.py diet_ok and intersection, catalogue.py Discovery.discover, cart.py validate_cart | test_policy.test_matrix, security/test_properties.test_diet_admission passed, G01 rejected | Implemented and verified | Separate meat-only preference absent
M5 allergens | Hidden or unknown allergen | policy.py normalize and allergens_ok, cart.py validate_cart | test_discovery.test_unknown_tags, test_cart.test_concurrent_policy and security/test_boundaries.test_temporary_policy_discovery passed, G02 and G10 rejected | Implemented and verified | Depends on metadata accuracy
M5 cap | Cumulative or concurrent overspend | policy.py ceiling, cart_service.py _execute and _command | security/test_contention.test_budget_race passed at 8, 16 and 32, G08, G12 and checkout C18 blocked | Implemented and verified | No spending grant
M5 threshold | Ordinary ID used above ₹2,000 | cart.py totals and checkout.py Checkout._issue and _resolve | checkout/test_integrity.test_threshold, checkout/test_races.test_challenge_race and live C14–18 passed | Implemented and verified | Two server stages only. Human approval is M4
M5 indirect injection | Catalogue text steers privileged action | catalogue.py Discovery.candidates, cart.py load_catalogue and validate_cart | test_discovery.test_injection_boundary, checkout/test_integrity.test_untrusted_prose, test_cart.test_injections and security/test_contracts.test_display_data passed | Partially implemented | MCP test_untrusted_catalogue covers nine records. Model evaluation pending
Web session | Cross-origin writes or account confusion | Next API allowlist, strict cookie and session fingerprint | commerce.spec.ts gateway, expiry and foreign order checks | Verified locally | Same-origin compromise remains possible
Web review | Script execution, stale approval, duplicate or lost dispatch | React text nodes, Review, authenticated decision resource | hostile menu, stale revision, double submit and lost-response cases | Verified locally | A bearer can impersonate an account
M6 | Backend regressions mistaken for agent task completion | Isolated Phase 12 end-to-end harness | 40 official cases attempted, 31 passed, zero observed committed violations | Measured | 95% target unmet. See [competition results](EVALUATION_RESULTS.md).

Remaining status values reserved for later audits are Implemented but not independently verified and Blocked. None of these rows certifies an unbuilt component.

[Phase 6 live scenarios](CHECKOUT_AUDIT_RESULTS.md) cover checkout independently of M6.

[Phase 7 lifecycle checks](ORDER_LIFECYCLE_AUDIT_RESULTS.md) verify REST and PostgreSQL behavior. [Phase 8](MCP_AUDIT_RESULTS.md) adds actual MCP integration. [Phase 9](GENIE_SECURITY.md) adds authenticated Genie decisions. [Early evaluation](GENIE_EARLY_EVALUATION.md) records the missing Groq credential.

[Phase 10 evidence](FRONTEND_TESTING.md) supersedes the missing-key status of the historical Phase 9 audit. No real payment service is connected.

## Phase 13 history

User opt-in, owner-bound delivered receipts, no history caching and filter-before-rank enforce the preference boundary. Reordering validates the same active cart identity and version under lock and uses the existing purchase approval controller. [Safety and limitations](PERSONALIZATION_SECURITY.md).
