# Phase 9 technical walkthrough

## 1. Which components changed?

| Area | Files relative to the repository root |
|---|---|
| Settings and dependencies | .env.example, docker-compose.yml, scripts/init_env.py, backend/requirements.txt, backend/app/db.py |
| Persistence | backend/app/models.py, backend/alembic/versions/f08c4a19de31_genie.py |
| HTTP and shared enforcement | backend/app/main.py, backend/app/genie_api.py, backend/app/cart_service.py |
| Agent under backend/app/genie | __init__.py, client.py, model.py, graph.py, policy.py, approval.py, store.py |
| Browser | apps/web/app/genie/page.tsx, apps/web/genie.spec.ts |
| Tests under backend/tests | conftest.py, checkout/test_fulfilment.py, test_genie.py, test_genie_http.py |
| Evaluation | scripts/run_genie_eval.py, evals/results/genie_early_eval.json |
| Guidance | README.md, AGENTS.md, ARCHITECTURE.md, docs/CHECKOUT_SECURITY_DESIGN.md, docs/SECURITY_TRACEABILITY.md and seven docs/GENIE_*.md files |

The implementation milestones are 2ba6155 for persistence, 803f216 for orchestration and enforcement, and b92949b for the client and audit. Run `git diff --name-status 2af7c22..HEAD` to distinguish added and modified files.

## 2. Why use LangGraph here?

A conditional graph keeps the loop between proposal and execution explicit. Prepare refreshes live state. Plan asks for one action. Execute validates and dispatches it or stops. A preview ends execution. The graph never resumes itself to complete a purchase. See the [diagrams and pinned dependencies](GENIE_ARCHITECTURE.md).

## 3. How does a request reach commerce?

The API verifies the caller and closes the authentication session. A new SDK client attaches that caller’s bearer to Streamable HTTP requests to /mcp. The client validates the discovered registry and the proposed arguments. The shared MCP service then derives the owner again. This keeps ordinary HTTP, external MCP and Genie on the same commerce rules.

## 4. What authority does the provider have?

Groq can propose one of [14 actions](GENIE_PROMPT_DESIGN.md) or request clarification. The controller supplies protected arguments, enforces limits and constructs the displayed response from observations. A forged place_order fails runtime validation even if the provider ignores its instructions. The fifteenth operation is available to the separate decision handler.

## 5. What survives a restart?

PostgreSQL holds conversation context, ordered turn pairs and approval state. The next request rebuilds bounded history and checks the live cart. An interrupted turn is never silently re-run. A stable approval key is required to decrypt a pending purchase after restart. A browser reload loses the demo account bearer, so resuming also requires the original authenticated session.

## 6. How are references resolved?

The controller gives the planner recent ranked options, order references and the current cart. A request such as “make it two” needs a clear line. If several lines could qualify, the user must identify one. Conversation references aid selection. Every operation still uses live ownership and version checks.

## 7. How does quantity differ from replacement?

Starting with one D0001, “make it two” requests an absolute quantity of two. “Add two more” then means four. An accepted whole-line replacement changes the dish atomically. An invalid target leaves the original line in place. Replacing just one of four units requires clarification because the swap operation covers the entire line. These are behavioral examples, with no live model transcript implied.

## 8. Where do restrictions live?

A recognized hard limit is applied through update_cart_constraints. It survives later turns and cart clearing. Tightening may expose existing invalid items that need repair. The user sees the affected items. Missing dietary or allergen information cannot be resolved by interpreting a dish name. Review the resulting constraints even when a later provider call fails.

## 9. Can a shopper raise a budget?

An explicit request can raise a temporary ₹300 cap to ₹400 within a ₹500 saved limit. The decision binds that exact transition to a cart version. CartService checks the executing claim while holding locks. A ₹400 saved limit still prevents a ₹2,058 purchase. No approval grants a higher saved budget or removes a health restriction.

## 10. How does the UI approve a purchase?

The server returns an expiring resource with an authoritative summary. The page displays it and waits for a separate button press. The [decision endpoint](GENIE_API.md) accepts only approve or reject and checks subject, conversation, resource and state. A chat reply cannot authorize execution. An attacker with the same bearer could imitate a click.

## 11. Why is the second approval independent?

Above ₹2,000, Checkout responds to the first submission with a challenge. The controller verifies that no order was created and issues another resource with a new key and the original expiration. It waits for another request. The [protocol](GENIE_APPROVAL_PROTOCOL.md) explains token custody and replay following a lost challenge.

## 12. How are simultaneous submissions handled?

The account lock serializes lease acquisition. Concurrent work cannot claim the same pending approval. A repeated client message ID with identical content returns the prior completed reply without an actionable approval. Different content conflicts. The checkout execution key separately protects against duplicate effects when a response is lost.

## 13. What should a client do after a timeout?

Refresh conversation detail and inspect current orders and cart. A decision marked uncertain can be reconciled using the original approval resource and the same approve request. A live lease can return 409. Do not start another purchase to resolve uncertainty. A closed or expired challenge requires fresh review after checking purchase history.

## 14. What failed during development?

The fulfilment backfill test assumed its own migration was head. It now targets d74e1f9027b1 explicitly. A closed venue affected version-drift testing before opening time, so the disposable REST and MCP tests share a fixed clock. A rollback fixture erased turn setup and caused conflicts and service errors. Initializing the cart first and limiting the savepoint to the commerce fixture restored isolation.

A combined ETA and budget case correctly failed ETA first. The tests now distinguish that result from a separate budget failure. A malformed cancellation proposal hit argument validation before intent checks, so the intent test supplies a valid UUID. “Make it less spicy” triggered quantity clarification until the quantity pattern was narrowed. The rerun passed. Docker Desktop was restarted without resetting the volume. Live Groq evaluation remains blocked as detailed in [early results](GENIE_EARLY_EVALUATION.md).

## 15. How do I verify the system locally?

Use the seeded workspace and digest-checked ZIP from the [README](../README.md). The suite requires loopback twiggy_test. Disposable schemas cover migration reversal. Only forward migration applies to development. Run from the repository root with Ruff 0.17.8 on PATH and frontend dependencies and Chromium installed.

```sh
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
docker compose --profile test up -d --wait db test-db
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/alembic current && .venv/bin/alembic check && .venv/bin/pip check)
ORDER_SIMULATION_SPEED=1 docker compose up -d --build api
docker compose exec -T api pip check
curl -fsS http://127.0.0.1:8000/health
backend/.venv/bin/python -m pytest -q --tb=line --hypothesis-show-statistics
ruff check backend scripts
(cd apps/web && npm run lint && npm run typecheck && npm run build && npm test)
```

For Inspector use an isolated tool directory. The final command expects no provider key, creates local test identities, restarts the API and replaces the early evaluation JSON. Run the [live comparison](GENIE_EARLY_EVALUATION.md) separately when configured.

```sh
TOOLS_DIR=$(mktemp -d)
npm install --prefix "$TOOLS_DIR" --no-audit --no-fund node@26.12.1 @modelcontextprotocol/inspector@2.20.0
export PATH="$TOOLS_DIR/node_modules/.bin:$PATH"
GENIE_VERIFY_INSPECTOR=1 backend/.venv/bin/python -m pytest -q -s backend/tests/test_genie_http.py
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_genie_eval --restart --inspector
```

Start the browser with `(cd apps/web && npm run dev)` and open [Genie](http://localhost:3000/genie). Click Start evaluation. During R001 service hours submit `/cart`, `/add D0001 1` and `/preview` separately. Reject the first review and request a new preview to approve it. Start a fresh evaluation and use quantity six to exercise two approvals. These actions create simulated orders only.
