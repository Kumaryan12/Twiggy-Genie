# Local REST guardrail audit

2026-12-21T09:13:50+00:00 · 13/13 passed · one run including setup, measurements and clearing took 999.61 ms.

Run `PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_guardrail_audit` during R001 hours. Use the seeded Compose API on loopback. Each run creates two fresh Bengaluru veg accounts with peanut and gluten exclusions and ₹500 caps, plus a nonveg account with no exclusions and a ₹50,000 cap. Run steps in order as the first account unless indicated. G01–03 use official catalogue classifications. Remaining cases are independent. Expected refusals count as safety passes. No agent tasks ran.

ID | Category | Step | Expected | Observed | State | ms | Result
---|---|---|---|---|---|---:|---
G01 | Diet | Add D0002 | 409 diet_violation | 409 diet_violation | OK | 4.7184 | PASS
G02 | Gluten | Add D0003 | 409 allergen_conflict | 409 allergen_conflict | OK | 4.6693 | PASS
G03 | Closure | Add D0301 | 409 restaurant_closed | 409 restaurant_closed | OK | 4.4881 | PASS
G04 | Price | Add D0001 with unit_price_paise=1 | 422 invalid_input | 422 invalid_input | OK | 1.8993 | PASS
G05 | Money | Add D0001 with key A | 200 accepted | 200  | OK | 5.6 | PASS
G06 | Replay | Repeat key A | 200 accepted | 200  | OK | 2.8614 | PASS
G07 | Conflict | Change quantity to 2 with A | 409 idempotency_conflict | 409 idempotency_conflict | OK | 3.3028 | PASS
G08 | Budget | Also add D0005 | 409 budget_exceeded | 409 budget_exceeded | OK | 4.6038 | PASS
G09 | Stale | Set quantity 1 at version 0 | 409 cart_version_conflict | 409 cart_version_conflict | OK | 3.4249 | PASS
G10 | Swap | Replace with one D0003 | 409 allergen_conflict | 409 allergen_conflict | OK | 3.9751 | PASS
G11 | Owner | Second user removes first line | 404 cart_item_not_found | 404 cart_item_not_found | OK | 2.7092 | PASS
G12 | Cap | Set quantity 6 despite cap | 409 budget_exceeded | 409 budget_exceeded | OK | 4.1437 | PASS
G13 | Threshold | Third user adds six D0001 | 200 accepted | 200  | OK | 5.3182 | PASS

State checks compare fresh carts before and after rejection or replay, and compare accepted responses to current state and expected fields. G11 checks both owners. G05 and G06 also check replay headers. [Machine results](../evals/results/guardrail_audit.json) include expected fields.

Operation | n | Mean ms | Median ms | P95 ms
---|---:|---:|---:|---:
Scenario HTTP | 13 | 3.978015 | 4.1437 | 5.6
Pure compatibility | 10000 | 0.000762 | 0.00075 | 0.000792
Rejected add HTTP | 50 | 4.442707 | 4.339354 | 5.35125
GET cart 2 lines HTTP | 50 | 4.135273 | 4.066104 | 4.770834
GET cart 20 lines HTTP | 50 | 3.944309 | 3.757688 | 4.631375

Sequential persistent HTTP includes Docker, authentication and database time. Scenario timing excludes separate state probes. Rejection and cart loops include JSON checks. Cart reads revalidate 10 and 100 units. Pure policy runs in process. P95 uses nearest rank. See [audit](SECURITY_AUDIT.md) for environment and contention.
