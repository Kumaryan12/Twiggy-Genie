# Phase 8 implementation report and walkthrough

The existing local API now accepts competition JWTs at `http://127.0.0.1:8000/mcp`. Both the official Python client and Inspector discovered the 15 tools and completed real simulated orders. Commerce, identities and delivery schedules remain in PostgreSQL. The [tool reference](MCP_TOOL_REFERENCE.md) gives every argument and representative response. The [client guide](MCP_CLIENT_SETUP.md) includes executable commands and the future Genie contract.

## Verification record

| Area | Observed locally |
|---|---|
| Regression | 393 Python tests passed in 22.26 seconds, including 44 new MCP cases. Nine Hypothesis properties produced 676 passing examples counted separately. Security, checkout, lifecycle, worker and PostgreSQL contention suites included. |
| Web | ESLint, TypeScript and Next.js 16.5.3 production build passed. Playwright passed both 375px and 1280px checks. No web changes. |
| Backend | Ruff lint passed. Changed Python files were formatted. The optional repository-wide formatter reported existing differences in backend/tests/test_cart.py, scripts/inspect_dataset.py and scripts/test_inspect_dataset.py. Unrelated files were left intact. |
| Docker | Existing Compose API rebuilt. Both health routes passed. Shutdown completed, restart preserved ownership and deadlines, and the worker advanced orders. A separate 22-call live REST check covered auth, profile, catalogue, all cart mutations, preview, placement, history, detail, tracking and cancellation. |
| Storage | Host and container pip checks passed. Alembic current and check reported d74e1f9027b1 and no upgrade operations. All 17 application tables remained. Compared all restaurants, dishes and tag links to the archive, matching 120, 3,000 and 3,133 respectively. Seven allergens. All 23 pre-phase orders remained. Verification including probes, benchmarks and the REST check added 29 simulated orders. |
| Clients | [40 Python checks and timing table](MCP_AUDIT_RESULTS.md), [aggregate JSON](../evals/results/mcp_audit.json), Inspector 2.20.0 with 15 validated schemas and 12 calls covering every mandatory tool. The documented Python read_cart example also passed. |
| Coverage limits | No LLM inference, agent evaluation, controller, payment, public endpoint, public visibility change or remote CI verification. |

An earlier full run passed 391 tests and failed the historical health assertion that /mcp was absent. The test client used an untrusted Host, so the new endpoint correctly returned 421. Moved the missing-route assertion to /api/missing-endpoint, preserving JSON 404 coverage. Dedicated transport tests now exercise both hosts and valid authentication. Added a separate high-value parent race before the final full run. Inspector initially warned about Node 26.0.0. Using a temporary 26.12.1 runtime resolved that compatibility issue.

### Local checks

With the seeded DB, ignored archive, Python environment and frontend dependencies prepared per README, use the following commands. Ruff is a standalone tool. Use the [client guide](MCP_CLIENT_SETUP.md) for the live workflow.

```sh
docker compose --profile test up -d --wait db test-db
docker compose --profile test config --quiet
(cd backend && .venv/bin/alembic current && .venv/bin/alembic check && .venv/bin/pip check)
backend/.venv/bin/python -m pytest -q --hypothesis-show-statistics
ruff check backend scripts
(cd apps/web && npm run lint && npm run typecheck && npm run build && npm test)
docker compose exec -T api pip check
git diff --name-status 8f1abc5..HEAD
git log --oneline 8f1abc5..HEAD
```

### Change map

- `c9f39ec` adds backend/app/mcp_server.py, backend/app/mcp_tools.py and backend/tests/test_mcp.py. It updates backend/app/db.py, backend/app/main.py, backend/requirements.txt, backend/tests/conftest.py, backend/tests/test_health.py, docker-compose.yml and .env.example.
- `0686999` adds scripts/run_mcp_audit.py, docs/MCP_AUDIT_RESULTS.md and evals/results/mcp_audit.json.
- Documentation adds MCP_ARCHITECTURE, MCP_CLIENT_SETUP, MCP_SECURITY, MCP_TOOL_REFERENCE and this walkthrough in docs. It updates README, ARCHITECTURE, AGENTS and docs/AUTHENTICATION, GUARDRAILS, SECURITY_TRACEABILITY and CHECKOUT_SECURITY_DESIGN. See [traceability](SECURITY_TRACEABILITY.md) for control-to-test mappings.

## Fifteen technical questions

### 1. How does an evaluator know this is MCP?

The official Inspector CLI used the URL directly and generated its own requests. It listed tools, inspected schemas and invoked all eight mandatory names. A separate Python Client negotiated a different protocol era. The SDK owns request parsing and JSON-RPC result framing. No audit shortcut invoked commerce methods in process.

### 2. Why choose the v2 low-level Server?

The installed 2.4.0 release handles both protocol eras while preserving the existing package pins. Constructor callbacks allow explicit tool definitions, closed schemas, stable failures and result shaping. The application controls exposure of domain fields without changing the SDK transport. See the [compatibility decision](MCP_ARCHITECTURE.md).

### 3. How does negotiation differ across clients?

Inspector sent 2025-11-25 on subsequent requests. The forced legacy Python client used initialize and the initialized notification. Auto mode used server/discover and 2026-07-28 per-request semantics. Clients should let the SDK select the correct lifecycle and avoid inferring a session from a previous call.

### 4. What starts and stops with FastAPI?

One lifespan enters the existing worker and SDK session manager. The exact ASGI path dispatches to the SDK app while the remaining routes retain REST middleware. On shutdown the manager exits and the worker receives its cooperative stop. Future processes recover pending deadlines from the database.

### 5. What prevents identity leakage?

The gate verifies a single header and checks the active account on each protected request. The tool reloads that UUID in its own session. Arguments cannot set owner identity. Eight concurrent live reads across two differently configured users returned exactly two distinct carts with the expected budgets and diets. Foreign operations returned missing-resource codes.

### 6. Why validate requests twice?

The HTTP gate enforces byte limits, valid JSON scalars and unique members while preserving protocol fields such as _meta. The tool model validates business arguments after SDK dispatch. Domain services then re-evaluate current authoritative facts. This handles both malformed input and eligibility that changes after search.

### 7. How do conversational restrictions survive a turn?

Search filters apply to one request. A client captures additional order allergies through update_cart_constraints and verifies the returned effective restrictions. A separate add uses the resulting version. If the add fails, the tighter policy persists. A client must surface any newly invalid lines for repair.

### 8. What happens when cart commands race?

The test issued four ordinary increments, four identical keyed increments and four competing additions on another limited account. Five units survived on the first user's single line. Three keyed invocations replayed. The second account admitted one unit and rejected three over-budget requests. Two absolute changes against one expected version produced one winner and one conflict.

### 9. How can retries avoid duplicate orders?

Each four-way placement race produced exactly one purchase per source cart. With a shared final key three calls replayed the same receipt. Without it three calls reported confirmation_already_used. Both ordinary and high-value final stages were tested. A live client also closed a cart response stream after headers, retried with the same key and observed one unit. This covers lost delivery after commit. It does not establish every network failure mode.

### 10. What does the high-value challenge prove?

At ₹2,058 the first accepted token yielded a child with the original expiry. Independent SQL showed zero orders until continuation and one afterwards. Four racing unkeyed parent submissions issued one challenge and three used-token failures. An owned child and a fresh key complete the second stage. These state transitions alone give no evidence about who decided.

### 11. Why can tracking change the database?

The immutable purchase captures PLACED. A separate fulfilment row stores the schedule. Tracking, cancellation and the worker can apply due transitions under lock. With a fixed clock advanced beyond completion, competing tracking, cancellation and a simulator batch produced one ordered five-event timeline through DELIVERED and a closed cancellation.

### 12. Which failures should a client retry?

On 401 obtain valid credentials. Correct protocol and schema errors before resending. Re-read a conflicting cart. Change an ineligible selection. Re-preview stale confirmations after review. When delivery is uncertain, preserve exact keys and reconcile state. An automatically repeated unkeyed increment can increase the quantity twice.

### 13. How is indirect injection tested?

Nine isolated records received instruction-like text in names, descriptions and cuisine. Menus omitted descriptions, treated visible strings as values and created no orders. Separate calls attempted forbidden actions. Ownership checks, strict schemas and policy still rejected them. Testing a real model's susceptibility requires a future agent harness.

### 14. What do the timings show?

Ten sequential local samples per operation included HTTP and database work. Median MCP search was 10.05 ms versus REST 8.93 ms. Median placement was 7.56 ms versus 7.22 ms. Connect and discovery have separate costs. Different client stacks and the small sample limit causal interpretation. The P95 here is the largest observation. Internet, model and human delays were excluded.

### 15. What remains before competition submission?

Obtain explicit approval for repository publication and deploy an HTTPS endpoint with restricted hosts and origins, appropriate rate limits and safe observability. Verify remote CI and rerun a client against the approved deployment. Later Genie work must use the same MCP tools through a trusted decision controller. Run natural-language evaluations separately and report their own denominator.
