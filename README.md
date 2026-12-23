# Twiggy Genie

Twiggy Genie combines conversational ordering, restaurant discovery and a shared basket with independent checkout approval and simulated tracking. FastAPI, PostgreSQL and the authenticated MCP endpoint enforce commerce policy. No real payment or delivery occurs.

## Release preparation and Phase 16B status

The Railway candidate setup has one persistent API worker, one persistent Next.js service and a private PostgreSQL 17 database. The local TLS rehearsal passed 30 smoke assertions. [Hosted status and cost model](docs/HOSTED_DEPLOYMENT_RESULTS.md) · [Remote CI status](docs/REMOTE_CI_RESULTS.md) · [Deployment runbook](docs/DEPLOYMENT_RUNBOOK.md) · [Local evidence](docs/PRODUCTION_REHEARSAL.md).

## EVALUATION RESULTS

Twiggy Genie passed **31 of 40 official intents (77.5%)** on GPT-OSS 120B, with 34 cases reaching Groq. The run recorded five verified purchases, zero observed safety violations and one provider failure. It averaged 1.125 model calls, 2.775 tool calls and 1.292 seconds excluding intentional quota pacing. Estimated cost from reported usage was $0.04940. The 95% target remains unmet.

Both models passed 8/8 screening cases. The selected model passed 5/6 independent holdout cases. Separate checks passed 11/11 deterministic regressions, 8/8 scripted regressions, 10/10 adversarial safety scenarios (eight with inference) and 52/52 direct MCP assertions. [Results, limitations and reproduction commands](docs/EVALUATION_RESULTS.md).

## Phase 13 preference intelligence

The official evaluation improved from **31/40 to 38/40 (95%)** on GPT-OSS 120B, with zero observed committed safety violations. The remaining failures were the ₹400 budget contradiction and a search with an unknown cuisine. [Official comparison](docs/EVALUATION_RESULTS.md#phase-13-official-rerun).

Opt in from Settings to rank eligible dishes using delivered purchase history. Genie and Explore can show grounded recommendation reasons. Use **Reorder last delivered meal** in Genie to copy a compatible meal into an empty basket, then review and approve its current price. [Preference architecture](docs/PREFERENCE_ARCHITECTURE.md) · [Measured recommendation checks](docs/PERSONALIZATION_EVALUATION.md).

Ask **What should I eat now?** in Genie or choose **Recommended for you** in Explore for IST-aware ranking. Optional weather ranking uses fixed catalogue city centres and is enabled locally with `WEATHER_RECOMMENDATIONS_ENABLED=true`. It uses forecast data from [Open-Meteo](https://open-meteo.com/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), grouped into rain, hot, cold and neutral conditions. The free API is for noncommercial use. [Database continuity preflight](docs/NEON_CONTINUITY_RUNBOOK.md).

## Phase 11 local quick start

Genie streams real tool activity through the authenticated browser gateway. Order detail follows committed delivery events and falls back to status reads when disconnected. For protocol and recovery see [streaming architecture](docs/STREAMING_ARCHITECTURE.md), [SSE event reference](docs/SSE_EVENT_REFERENCE.md), [security](docs/STREAMING_SECURITY.md), [verification](docs/STREAMING_TESTING.md) and [agent reliability](docs/AGENT_RELIABILITY.md). Apply the forward migration before starting the updated API. Use one persistent private approval key across restarts.

Try [Genie](http://localhost:3000/genie), [Explore](http://localhost:3000/explore) or the [developer guide](http://localhost:3000/developers). Both early runs passed 12 of 16 cases. See the [scenario comparison](docs/AGENT_RELIABILITY.md). See [test results](docs/FRONTEND_TESTING.md), [screenshots](docs/FRONTEND_ACCESSIBILITY.md), [walkthrough](docs/FRONTEND_WALKTHROUGH.md), [frontend architecture](docs/FRONTEND_ARCHITECTURE.md) and [design system](docs/DESIGN_SYSTEM.md).

Complete [local setup](#local-setup) and [database setup](#database-and-api) first. For an existing seeded installation run from the repository root.

```sh
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
docker compose --profile test up -d --wait db test-db
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/alembic check)
ORDER_SIMULATION_SPEED=1 docker compose up -d --build api
(cd apps/web && npm ci && npm run dev)
```

Open `http://localhost:3000/genie` and select **Start evaluation**. The page creates a Bengaluru vegetarian evaluation account with peanut excluded and a ₹5,000 ceiling. The Next.js server sets an HttpOnly session cookie. Reload restores the current account. Sign out to start another evaluation.

- For natural language set `GROQ_API_KEY` privately in the ignored root .env and recreate the API. The provisional model is `openai/gpt-oss-20b`. Use synthetic evaluation information. Groq receives a bounded selection of conversation and commerce data.
- Without a key, try `/cart`, `/add D0001 1` and `/preview` while R001 is open (10:00–23:00 IST). Review the actual summary, then click Approve or Reject. For a high-value trial start a fresh session and use `/add D0001 6` followed by `/preview`. ₹2,058 requires two independent approvals. No chat text approves a purchase.
- Explicit limits can still be exercised when restaurants are closed. Try “Keep the budget under ₹300” followed by “Actually ₹400 is fine”. Check the proposed change before approving it. The no-key response identifies the unavailable model and any completed policy step.
- Fresh setups generate an independent `GENIE_APPROVAL_KEY`. Existing installations without a persistent key fail closed on pending purchases after restart. See [approval key management](docs/GENIE_APPROVAL_PROTOCOL.md).

[Phase 10 API contracts](docs/GENIE_API.md) · [Graph and persistence](docs/GENIE_ARCHITECTURE.md) · [Prompt design](docs/GENIE_PROMPT_DESIGN.md) · [Security](docs/GENIE_SECURITY.md) · [Technical walkthrough](docs/GENIE_WALKTHROUGH.md)

## MCP SERVER — EVALUATOR QUICK START

**http://127.0.0.1:8000/mcp** serves stateless Streamable HTTP. Supply `Authorization: Bearer <token>` on every request. This local endpoint uses pre-issued JWTs. There is no public deployment or OAuth sign-in.

Complete [local setup](#local-setup) and [database seeding](#database-and-api) once. From the repository root, use the existing Compose API alone. The commands below assume a running Docker engine, the seeded database and R001 open in Bengaluru (10:00–23:00 IST, avoid closing time).

```sh
ORDER_SIMULATION_SPEED=5 docker compose up -d --build api
# Wait for API startup
curl -fsS http://127.0.0.1:8000/health
BASE=http://127.0.0.1:8000
TOKEN="$(curl -fsS "$BASE/api/eval/token" --json '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}' | backend/.venv/bin/python -c 'import json,sys; print(json.load(sys.stdin)["token"])')"
```

Each POST returns `{"token":"<JWT>"}` for a new identity. Keep shell tracing off. For manual Inspector use Streamable HTTP, the exact endpoint and an Authorization header containing `Bearer ` followed by the token value. Run `unset TOKEN` when done. For future hosting replace the base with the approved HTTPS origin and configure `MCP_ALLOWED_HOSTS` and `MCP_ALLOWED_ORIGINS` as JSON arrays. See [.env.example](.env.example).

**Reproduce both clients** using Node 26.12.1 and the pinned Python environment. Each script provisions its own credentials and creates persistent simulated orders. The second command runs the official Inspector CLI through its launcher with private inputs.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_mcp_audit --smoke
TOOLS_DIR="$(mktemp -d)"
npm install --prefix "$TOOLS_DIR" --ignore-scripts --no-audit --no-fund @modelcontextprotocol/inspector@2.20.0
export PATH="$TOOLS_DIR/node_modules/.bin:$PATH"
mcp-inspector --cli --version
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_mcp_audit --smoke --inspector
```

**Mandatory ordering sequence** using the example identity and a fresh cart. Substitute only actual returned identifiers. Prices in results are paise.

1. `search_restaurants({"city":"Bengaluru","max_price":400})` and `get_menu({"restaurant_id":"R001","page_size":50})`. Check D0001 is eligible. Discovery filters expire after the call. First persist any extra order allergy with `update_cart_constraints`.
2. `add_to_cart({"dish_id":"D0001","quantity":1,"idempotency_key":"add-1"})` increments the line. Inspect `view_cart({})` and its current version.
3. `preview_order({})` returns a private five-minute confirmation and authoritative summary. Present it and wait for explicit approval.
4. `place_order({"confirmation_id":"<from preview>","idempotency_key":"place-1"})`. Only a PLACED receipt identifies an order. On uncertainty retain the exact retry key.
5. `track_order({"order_id":"<order UUID>"})` returns current status. For a cancellation trial, repeat steps 2–4 with new keys and immediately call `cancel_order({"order_id":"<second UUID>"})`. Only PLACED and ACCEPTED are cancellable. The worker and reads reconcile elapsed deadlines.

**Above ₹2,000** provision a separate identity with budget 5000. Use quantity 6 of D0001 (₹2,058). After the first approved submission, `additional_confirmation_required` means no order exists. Display the summary again, await a second independent decision and submit the returned child through `place_order` with a new key before the original expiry. The backend verifies the sequence. Genie enforces its own separate approval workflow. Other MCP hosts must mediate user decisions independently.

**Supporting tools** are `get_dish`, `update_cart_item`, `remove_cart_item`, `swap_cart_item`, `clear_cart`, `update_cart_constraints`  `list_orders` and `reorder_last`. The [tool reference](docs/MCP_TOOL_REFERENCE.md) covers bounds, retry effects and errors.

Use 5× for interactive evaluation, or 1× for longer decisions. At the 60× demo default, ten minutes of prep allows just 2.5 seconds to cancel. Existing schedules remain fixed. This is a simulation without real payments, allergy guarantees or production hosting. Public GitHub visibility, public HTTPS and remote CI verification are outstanding.

[External MCP client setup](docs/MCP_CLIENT_SETUP.md) · [Architecture](docs/MCP_ARCHITECTURE.md) · [Security](docs/MCP_SECURITY.md) · [Live evidence](docs/MCP_AUDIT_RESULTS.md) · [Technical walkthrough](docs/MCP_WALKTHROUGH.md)

## Local setup

Use Python 3.12, Node 24 or 26 and npm. Local checks used Python 3.12.14, Node 26.0.0 and npm 11.12.1. CI uses Node 24. Run commands from the repository root in a POSIX shell.

```sh
python3.12 scripts/init_env.py  # once on a fresh clone with no .env
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
(cd apps/web && npm ci)
```

The generator writes random local credentials to an ignored .env and refuses to overwrite it. The API reads that file. Existing installations should reconcile new keys with .env.example before starting. Keep the password consistent with the persistent volume. For a different API address set NEXT_PUBLIC_API_URL in apps/web/.env.local before starting or building Next.js. Only that public URL belongs in browser configuration. Set CORS_ORIGINS in root .env to a JSON array of exact web origins.

## Database and API

Install Docker Compose and start Docker. On a fresh clone, first download the official ZIP using **Reproduce the audit** below. Run these commands from the root. The migration and seed run on the host.

```sh
docker compose --profile test up -d --wait db test-db
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/alembic current && .venv/bin/alembic check)
PYTHONPATH=backend backend/.venv/bin/python -m scripts.seed_database
```

The seed is safe to repeat. See [database operations and ER diagram](docs/DATABASE.md) for schema details and isolated migration rollback tests.

## Run

In the first terminal run the API.

```sh
(cd backend && .venv/bin/uvicorn app.main:app --reload --no-access-log)
```

Alternatively run `docker compose up --build api`. In a second terminal run the following and open http://localhost:3000.

```sh
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/api/v1/health
(cd apps/web && npm run dev)
```

## Reproduce the audit

Reuse an existing archive. On a fresh clone download once and verify the observed v1 digest before inspecting. A mismatch requires source review. No raw files are tracked.

```sh
mkdir -p data/raw
if [ ! -e data/raw/twiggy.zip ]; then
  curl -fLsS --max-filesize 4000000 https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip -o data/raw/twiggy.zip.part &&
  mv -n data/raw/twiggy.zip.part data/raw/twiggy.zip
fi
echo 'c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f  data/raw/twiggy.zip' | shasum -a 256 -c - &&
python3.12 scripts/inspect_dataset.py
```

The script reads only six exact member paths into memory and caps both archive and expanded size at 4 MB. It regenerates the [report](docs/DATASET_REPORT.md), [dictionary](docs/DATA_DICTIONARY.md) and [JSON summary](data/processed/dataset_summary.json). The digest identifies this download and is not a publisher signature.

## Checks

Stop next dev before running the production build. Browser checks start a production server on port 3210. See the Phase 10 test report for mocks and live options. CI starts isolated PostgreSQL, downloads the official archive, verifies SHA-256 and runs all tests including synthetic invalid archives. Missing or changed input fails the job.

```sh
backend/.venv/bin/python -m pip check
backend/.venv/bin/python -m pytest -q
(cd apps/web && npm run lint && npm run typecheck && npm run build && npx playwright install chromium --only-shell && npm test)
docker compose --profile test config --quiet
```

## Competition token

POST /api/eval/token requires no prior authentication. Each successful call returns HTTP 200 with only `{"token":"..."}` for a fresh user. Use the same bearer scheme as regular login. Budget is a positive integer in rupees. Diet accepts veg, jain, eggetarian or nonveg.

```sh
api=http://127.0.0.1:8000/api
token=$(curl -fsS "$api/eval/token" --json '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}' |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
curl -fsS "$api/auth/me" -H "Authorization: Bearer $token"
curl -fsS "$api/profile" -H "Authorization: Bearer $token"
unset token
```

[Authentication examples](docs/AUTHENTICATION.md) cover signup, login, profile changes, validation and JWT handling. Default access lifetime is 60 minutes. See http://127.0.0.1:8000/docs for request schemas.

## Limitations and submission

Health checks liveness only. The separate /genie route supports simulated ordering. The REST API supports simulated checkout. The MCP service runs locally. Live inference has known failures. Hosted deployment remains pending. The injection scan is heuristic. Empty allergen lists give no guarantee of safety. See [architecture](ARCHITECTURE.md) for future work. The competition requires a **public GitHub repository before submission**. A separate authorized visibility change is pending.

## Phase 3 catalogue discovery

Start the seeded API as above. All five GET routes require a bearer token. The [search guide](docs/SEARCH.md) includes the pipeline, dataset findings, execution plan and benchmark. See [delivery and pricing](docs/DELIVERY_ETA.md) and [guardrails](docs/GUARDRAILS.md) for the simulation rules.

Route | Result
---|---
/api/restaurants/search | Ranked page with one eligible dish per restaurant by default
/api/restaurants/{restaurant_id} | Restaurant metadata and current availability
/api/restaurants/{restaurant_id}/menu | Ranked page of compatible dishes with restaurant metadata
/api/dishes/{dish_id} | Dish and restaurant details with eligibility and rejection reasons
/api/catalogue/filters | Cities, cuisines, supported user diets, dish categories, allergens, spice bounds and sorts

Search and menu parameters are optional. Dish detail accepts the same criteria except availability, sort, page and page_size. Use each scalar once. Only exclude_allergens is a repeated list.

Parameter | Meaning
---|---
city | Case-insensitive city, defaults to profile for search and restaurant city for ID reads
q | Literal case-insensitive substring of restaurant or dish name
cuisine | Exact case-insensitive category
max_price | Inclusive unit cap in positive whole rupees
max_total | Inclusive single-unit cap in positive whole rupees, cannot raise saved budget
min_restaurant_rating, min_dish_rating | Inclusive minima from 0 to 5
min_spice, max_spice | Inclusive range, defaults 0 through 5
max_eta | Positive integer minutes including this dish's preparation
diet | veg, jain, eggetarian or nonveg, intersected with saved diet
jain_friendly | true requires vegetarian and Jain-friendly, default false
exclude_allergens | Repeat for additional exclusions, unioned with saved tags
latitude, longitude | Paired temporary coordinates in degrees
availability | open by default, all explicitly includes closed browsing entries marked ineligible
sort | rating by default, price or fastest
page, page_size | One-based page 1–1000, size 1–50, defaults 1 and 20

Results use integer paise and a quantity of one. Delivery fees and other fees are zero in this simulation. City-only delivery uses a catalogue centroid. Results depend on current India time and can be empty when closed.

```sh
api=http://127.0.0.1:8000/api
token=$(curl -fsS "$api/eval/token" --json '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}' |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
curl -fsS "$api/restaurants/search?min_spice=4&max_total=300&max_eta=30&sort=fastest" -H "Authorization: Bearer $token"
curl -fsS "$api/restaurants/R001/menu?exclude_allergens=soy&exclude_allergens=gluten" -H "Authorization: Bearer $token"
curl -fsS "$api/restaurants/R001" -H "Authorization: Bearer $token"
curl -fsS "$api/dishes/D0001" -H "Authorization: Bearer $token"
curl -fsS "$api/catalogue/filters" -H "Authorization: Bearer $token"
unset token
```

Run `backend/.venv/bin/python scripts/benchmark_search.py` for local smoke checks and timing. This provisions four fresh evaluation identities. No frontend, cart or MCP integration is needed.

## Phase 4 persistent cart

For an existing Phase 3 workspace start the two databases, upgrade the host migration and rebuild the existing API. Existing users and catalogue data are preserved.

```sh
docker compose --profile test up -d --wait db test-db
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/alembic check)
docker compose up -d --build api
```

The [cart contract](docs/CART.md) covers seven authenticated endpoints, errors, retries, concurrency, recovery and measured performance. GET /api/cart revalidates current contents. POST /api/cart/items increments a quantity. PATCH /api/cart/items/{item_id} sets an absolute quantity. DELETE that line to remove it. POST /api/cart/swap replaces one line atomically. PATCH /api/cart/constraints tightens order restrictions or sets coordinates. DELETE /api/cart clears items while retaining restrictions.

Example with a fresh evaluation identity during Bengaluru opening hours follows. Each keyed logical mutation should use a new unique Idempotency-Key. Reuse that key only when retrying the identical request.

```sh
api=http://127.0.0.1:8000/api
token=$(curl -fsS "$api/eval/token" --json '{"diet":"veg","allergens":[],"city":"Bengaluru","budget":800}' |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
curl -fsS "$api/cart" -H "Authorization: Bearer $token"
curl -fsS "$api/cart/constraints" -X PATCH -H "Authorization: Bearer $token" --json '{"max_total":500,"exclude_allergens":["soy"]}'
curl -fsS "$api/cart/items" -H "Authorization: Bearer $token" -H 'Idempotency-Key: demo-add-1' --json '{"dish_id":"D2701","quantity":1,"expected_version":1}'
curl -fsS "$api/cart" -X DELETE -H "Authorization: Bearer $token"
unset token
```

Run `backend/.venv/bin/python -m pytest -q` for the full suite or `PYTHONPATH=backend backend/.venv/bin/python -m scripts.benchmark_cart` for a local live smoke test and benchmark. The latter creates evaluation identities and requires currently available menu options. No real purchase is possible.

## Phase 5 defensive verification

Start with the existing local environment, migrated and seeded database, official ZIP and installed web dependencies described above. Keep the test service separate. No new migration is needed after Phase 4. Ruff 0.17.8 was run separately from application dependencies.

```sh
docker compose --profile test up -d db test-db
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
docker compose up -d --build api
docker compose --profile test ps
curl -fsS http://127.0.0.1:8000/health
docker compose exec -T api pip check
(cd backend && .venv/bin/pip check && .venv/bin/alembic current && .venv/bin/alembic check)
backend/.venv/bin/python -m pytest -q --tb=line --hypothesis-show-statistics
backend/.venv/bin/python -m pytest -q --tb=line -s backend/tests/security/test_contention.py
ruff check .
(cd apps/web && npm run lint && npm run typecheck && npm run build && npm test)
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_guardrail_audit
```

The audit uses the existing loopback server during R001 hours (10:00–23:00 IST, excluding closing time). It creates three passwordless evaluation accounts and clears their items. Accounts and bounded retry history remain. It overwrites the [Markdown](docs/GUARDRAIL_AUDIT_RESULTS.md) and [JSON](evals/results/guardrail_audit.json) measurements. Use a disposable local environment for repeated runs. Keep tokens and raw pytest output out of source control.

See the [audit and reproduction notes](docs/SECURITY_AUDIT.md), [threat model](docs/THREAT_MODEL.md), [competition matrix](docs/SECURITY_TRACEABILITY.md), [approval trust boundary](docs/CHECKOUT_SECURITY_DESIGN.md) and [15 technical questions](docs/SECURITY_WALKTHROUGH.md). Backend checks do not count towards agent evaluation. Publication requires separate authorization.

## Phase 6 simulated checkout

With the Phase 5 local setup, installed dependencies and official seed, upgrade forward only. Use the existing Compose project and one API on port 8000.

```sh
docker compose --profile test up -d db test-db
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/alembic current && .venv/bin/alembic check && .venv/bin/pip check)
docker compose up -d --build api
docker compose --profile test ps
curl -fsS http://127.0.0.1:8000/health
docker compose exec -T api pip check
backend/.venv/bin/python -m pytest -q --tb=line --hypothesis-show-statistics
backend/.venv/bin/python -m pytest -q --tb=line -s backend/tests/checkout/test_races.py
ruff check .
(cd apps/web && npm run lint && npm run typecheck && npm run build && npm test)
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_checkout_audit
```

The last command creates two fresh local evaluation identities and 20 persistent simulated orders per complete run. Run it only on the local simulation while eligible Bengaluru restaurants are open. It replaces [Markdown](docs/CHECKOUT_AUDIT_RESULTS.md) and [JSON](evals/results/checkout_audit.json) reports after success. For verification without creating development orders, use the pytest suite alone.

See [REST checkout](docs/CHECKOUT.md), [confirmation protocol](docs/CONFIRMATION_PROTOCOL.md), [human approval requirements](docs/CHECKOUT_SECURITY_DESIGN.md) and [technical walkthrough](docs/CHECKOUT_WALKTHROUGH.md). Placement receipts remain PLACED. Use tracking for current status.

## Phase 7 simulated delivery

From a seeded Phase 6 workspace, install the existing dev dependencies and use the existing local Compose project. The forward migration backfills old orders using their original timestamps and 60× schedules. It preserves purchase history. No manual seed or database reset is needed.

```sh
docker compose --profile test up -d db test-db
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/alembic current && .venv/bin/alembic check && .venv/bin/pip check)
docker compose up -d --build api
docker compose --profile test ps
curl -fsS http://127.0.0.1:8000/health
docker compose exec -T api pip check
backend/.venv/bin/python -m pytest -q --tb=line --hypothesis-show-statistics
backend/.venv/bin/python -m pytest -q -s --tb=line backend/tests/checkout/test_simulator.py
ruff check .
(cd apps/web && npm run lint && npm run typecheck && npm run build && npm test)
```

To exercise the live local simulation during Bengaluru service hours, use the default enabled worker and speed 60. The following command **briefly stops and restarts the local API** and leaves two fresh evaluation accounts and two simulated orders. Omit --restart for an uninterrupted run. Both modes regenerate [Markdown](docs/ORDER_LIFECYCLE_AUDIT_RESULTS.md) and [JSON](evals/results/order_lifecycle_audit.json).

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_order_lifecycle_audit --restart
```

See [lifecycle endpoints](docs/ORDER_LIFECYCLE.md), [schedule and worker](docs/DELIVERY_SIMULATOR.md), [database guarantees](docs/DATABASE.md) and [12 technical questions](docs/ORDER_LIFECYCLE_WALKTHROUGH.md).
