# Competition security traceability

Paths are relative to backend/app and backend/tests. Test references below passed locally unless explicitly pending. Status describes only the named control.

ID | Threat or failure | Implementation and source | Automated evidence and observed result | Status | Limit
---|---|---|---|---|---
M1 | Forged or cross-user access | security.py authenticate, routes.py update and evaluation, cart_service.py _active | test_api.test_bearer, test_cart.test_isolation, security/test_contracts.test_assignment and test_provision passed, G11 returned 404 | Implemented and verified | No distributed revocation
M2 hours | Old eligibility at closure | delivery.py available and cart.py validate_cart | test_delivery.test_hours, test_cart.test_after_discovery_closure passed, G03 refused | Implemented and verified | Server instant only
M2 money and ETA | Client prices, changed prep, incorrect sum | delivery.py estimate and quote, cart.py cart_eta and totals | test_cart.test_catalogue_change, test_eta and security/test_properties.test_money passed, G05 charged 34300 paise | Implemented and verified | Simulated travel and zero fees
M3 | Reused or foreign checkout identifier | Future preview and placement, [design](CHECKOUT_SECURITY_DESIGN.md) | Pending replay, expiry and cross-owner tests | Planned | No confirmation record or checkout
M4 | Model invents user consent | Future trusted approval channel | Pending human denial and concurrent placement tests | Planned | No MCP or Genie approval
M5 diet | Saved or order diet weakened | policy.py diet_ok and intersection, catalogue.py Discovery.discover, cart.py validate_cart | test_policy.test_matrix, security/test_properties.test_diet_admission passed, G01 rejected | Implemented and verified | Separate meat-only preference absent
M5 allergens | Hidden or unknown allergen | policy.py normalize and allergens_ok, cart.py validate_cart | test_discovery.test_unknown_tags, test_cart.test_concurrent_policy and security/test_boundaries.test_temporary_policy_discovery passed, G02 and G10 rejected | Implemented and verified | Depends on metadata accuracy
M5 cap | Cumulative or concurrent overspend | policy.py ceiling, cart_service.py _execute and _command | security/test_contention.test_budget_race passed at 8, 16 and 32, G08 and G12 blocked | Implemented and verified | No spending grant
M5 threshold | Excess spending without extra approval | cart.py totals | test_cart.test_threshold passed at boundary, G13 set flag | Partially implemented | Flag verified, human approval pending
M5 indirect injection | Catalogue text steers privileged action | catalogue.py Discovery.candidates, cart.py load_catalogue and validate_cart | test_discovery.test_injection_boundary, test_cart.test_injections and security/test_contracts.test_display_data passed | Partially implemented | Only deterministic service boundary verified. Schedule model and tool tests at integration
M6 | Backend regressions mistaken for agent task completion | Future end-to-end harness | No agent tasks executed. REST evidence only in [runner results](GUARDRAIL_AUDIT_RESULTS.md) | Planned | Requires future agent and MCP

Remaining status values reserved for later audits are Implemented but not independently verified and Blocked. None of these rows certifies an unbuilt component.
