# Checkout audit

2026-12-21T14:41:05+00:00 · 18/18 passed · 723.21 ms including setup, SQL checks and measurement loops.

Run `PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_checkout_audit` against the local seeded Compose API and database while Bengaluru menus are available. This creates two evaluation accounts and leaves 20 simulated orders including the timing samples. The report is replaced only after a complete passing run. No human or agent evaluation was performed.

ID | Action | Verified outcome | Result
---|---|---|---
C01 | Provision evaluation identities | Two authenticated sessions | PASS
C02 | Search an open menu | Eligible veg selection | PASS
C03 | Add one unit | Current authoritative amount | PASS
C04 | Preview | 200 preview and no order | PASS
C05 | Omit confirmation | 422 confirmation_required | PASS
C06 | Unknown identifier | 404 confirmation_not_found | PASS
C07 | Ordinary placement | 200 PLACED, one order | PASS
C08 | Reuse without key | 409 confirmation_already_used | PASS
C09 | Retry same key | Original result and one order | PASS
C10 | Preview new cart | Different source cart | PASS
C11 | Edit after preview | Version advanced | PASS
C12 | Stale confirmation | 409 confirmation_cart_changed, no order | PASS
C13 | Other user's confirmation | 404 confirmation_not_found | PASS
C14 | High-value preview | Total above threshold | PASS
C15 | First high-value stage | 202 additional_confirmation_required, no order | PASS
C16 | Second high-value stage | 200 PLACED, one order | PASS
C17 | Repeat final placement | Same order and count remains one | PASS
C18 | Request high basket under ₹400 cap | 409 budget_exceeded and empty cart | PASS

Operation | Samples | Mean ms | Median ms | P95 ms
---|---:|---:|---:|---:
Preview | 21 | 5.810022 | 5.506208 | 7.533041
Invalid confirmation | 10 | 3.607642 | 3.054792 | 7.666041
Ordinary placement | 10 | 6.915183 | 6.413833 | 11.102958
Validation (server) | 30 | 2.71399 | 2.6159 | 3.7668
High first stage | 10 | 6.580387 | 6.462959 | 7.559708
High final placement | 10 | 6.895138 | 6.454334 | 9.685334

Persistent sequential loopback HTTP including authentication, PostgreSQL and Docker. Timing excludes separate read-only count checks. Server validation covers successful confirmation lookup through locked snapshot comparison after the profile lock, before writes. Nearest-rank P95. See [checkout](CHECKOUT.md) for environment and contention.
