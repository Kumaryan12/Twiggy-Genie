# Twiggy Genie

Twiggy Genie is an AI-powered conversational food ordering platform with strict server-side safety guardrails, an authenticated Model Context Protocol (MCP) server, independent human checkout approval, simulated delivery tracking, purchase-history personalization, Hinglish/voice input, IST meal ranking with optional weather context, and shared group ordering.

No real payments, real deliveries, or medical allergy guarantees occur. Every commerce action runs against deterministic backend rules enforced in FastAPI and PostgreSQL.

## Problem statement

LLM ordering assistants often fail silently on real-world constraints: leaking dietary or allergen violations, trusting prompt-injection text inside catalogue descriptions, submitting stale carts, duplicating orders on retry, or treating model-generated text as user approval. Twiggy Genie separates **planning** (LangGraph + Groq) from **enforcement and execution** (deterministic domain services behind authenticated MCP and REST) so untrusted model outputs and catalogue text can never bypass ownership, diet, allergen, budget, availability, or approval checks.

## Live deployment URLs

| Surface | URL |
|---|---|
| Frontend (Vercel) | https://twiggy-genie-ochre-seven.vercel.app |
| Backend API & Readiness (Render) | [Health](https://twiggy-genie-api-6mtk.onrender.com/health) · [Readiness](https://twiggy-genie-api-6mtk.onrender.com/ready) |
| MCP Streamable HTTP endpoint (Render) | https://twiggy-genie-api-6mtk.onrender.com/mcp |
| Evaluation token (Render, POST) | https://twiggy-genie-api-6mtk.onrender.com/api/eval/token |

> **26 December 2026 release.** Vercel frontend `f165f5b84e570df39e999795b2f78053e203556e`. Render backend `1b35b213e714e0736c7ae43a3702013697cd0cb2`. The release updated only the frontend. The repository remains private pending dataset redistribution clearance. See the [release checklist](docs/RELEASE_CHECKLIST.md).

## MCP server & evaluator quick start

1. For an authorized evaluation, POST JSON to the evaluation token URL above. A request such as `{"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500}` creates a fresh passwordless profile. Budget is in rupees.
2. Use the response's `token` in the `Authorization: Bearer <token>` header of a Streamable HTTP MCP client. Keep it in memory. Connect at the exact `/mcp` path, initialize, then call `tools/list`. Expect 16 closed input schemas.
3. Start with `search_restaurants` and call `get_menu` with a returned `restaurant_id`. Use the original dish IDs. Discovery filters apply to that query. Persist additional restrictions with `update_cart_constraints` before adding items.
4. Inspect the cart and request a preview. External clients must obtain an explicit user decision before passing a private confirmation to `place_order`. An additional challenge requires a new decision. In Genie the server-side approval controller handles these secrets.

[Hosted developer guide](https://twiggy-genie-ochre-seven.vercel.app/developers) · [Tool inputs and results](docs/MCP_TOOL_REFERENCE.md) · [Client setup](docs/MCP_CLIENT_SETUP.md)

## Verified screenshots

Existing screenshots captured from the local Playwright verification suites (no fabricated imagery; no group-ordering screenshot was captured in the automated run):

| View | Desktop (1440px) | Mobile (390px) |
|---|---|---|
| Landing | ![Landing 1440px](docs/screenshots/frontend/landing-1440.png) | ![Landing 390px](docs/screenshots/frontend/landing-390.png) |
| Genie chat | ![Genie 1440px](docs/screenshots/frontend/genie-1440.png) | ![Genie 390px](docs/screenshots/frontend/genie-390.png) |
| Explore catalogue | ![Explore 1440px](docs/screenshots/frontend/explore-1440.png) | ![Explore 390px](docs/screenshots/frontend/explore-390.png) |
| Independent approval modal | ![Approval 1440px](docs/screenshots/frontend/approval-1440.png) | ![Approval 390px](docs/screenshots/frontend/approval-390.png) |
| Personalized recommendations | ![Recommendation 1440px](docs/screenshots/preferences/recommendation-1440.png) | ![Recommendation 390px](docs/screenshots/preferences/recommendation-390.png) |
| SSE streaming tool trace | ![Trace 1440px](docs/screenshots/stream/trace-1440.png) | ![Trace 390px](docs/screenshots/stream/trace-390.png) |

**Photography.** Gursher Gill photographed the hero thali and Eyes2Soul (George Mathew) photographed the editorial spread. Both Pexels images illustrate the interface. Catalogue availability and dietary information come from the backend. [Photo sources and licence](apps/web/public/images/CREDITS.md)

## Competition requirements traceability

| Category | Capability | Primary source files | Verification tests | Status |
|---|---|---|---|---|
| **Mandatory** | Fresh passwordless evaluation token (`POST /api/eval/token`) | `backend/app/routes.py`, `backend/app/security.py`, `backend/app/schemas.py` | `backend/tests/test_api.py`, `backend/tests/test_evaluation.py` | Local tests and earlier hosted checks (`8e1ea8e`) |
| **Mandatory** | Accounts, Argon2id passwords, JWT auth & HttpOnly web session | `backend/app/security.py`, `backend/app/routes.py`, `apps/web/app/api/[...path]/route.ts` | `backend/tests/test_api.py`, `apps/web/commerce.spec.ts` | Local tests and earlier hosted checks (`8e1ea8e`) |
| **Mandatory** | Restaurant & dish discovery with hard policy filters & IST hours | `backend/app/catalogue.py`, `backend/app/discovery_api.py`, `backend/app/delivery.py`, `backend/app/policy.py` | `backend/tests/test_discovery.py`, `backend/tests/test_policy.py`, `backend/tests/test_delivery.py` | Local tests and earlier hosted checks (`8e1ea8e`) |
| **Mandatory** | Persistent cart, monotonic constraints & idempotent retries | `backend/app/cart.py`, `backend/app/cart_service.py`, `backend/app/cart_api.py` | `backend/tests/test_cart.py`, `backend/tests/security/test_contention.py`, `backend/tests/security/test_properties.py` | Local tests and earlier hosted checks (`8e1ea8e`) |
| **Mandatory** | Short-lived preview, confirmation ID & atomic checkout (`> ₹2,000` 2nd approval) | `backend/app/checkout.py`, `backend/app/order_api.py` | `backend/tests/checkout/test_protocol.py`, `test_races.py`, `test_integrity.py` | Local tests and earlier hosted checks (`8e1ea8e`) |
| **Mandatory** | Simulated delivery lifecycle & cancellation cutoff | `backend/app/orders.py`, `backend/app/fulfilment.py`, `backend/app/simulator.py` | `backend/tests/checkout/test_fulfilment.py`, `test_simulator.py`, `test_tracking.py` | Local tests and earlier hosted checks (`8e1ea8e`) |
| **Mandatory** | Authenticated Streamable HTTP MCP server (`/mcp`, 16 tools) | `backend/app/mcp_server.py`, `backend/app/mcp_tools.py` | `backend/tests/test_mcp.py`, `scripts/run_mcp_audit.py` | Local tests and earlier hosted checks (`8e1ea8e`) |
| **Mandatory** | LangGraph Genie agent using MCP + independent approval controller | `backend/app/genie/`, `backend/app/genie_api.py` | `backend/tests/test_genie.py`, `backend/tests/test_genie_http.py`, `apps/web/genie.spec.ts` | Local tests and earlier hosted checks (`8e1ea8e`) |
| **Mandatory (M6)** | Official 40-case evaluation suite & safety checks | `evals/`, `scripts/run_evals.py`, `docs/EVALUATION_RESULTS.md` | `evals/results/runs/official13/` | **38/40 (95%)** baseline (historical Phase 13, GPT-OSS 120B) |
| **Good-to-have** | Prompt-injection exclusion (catalogue descriptions dropped from discovery/model) | `backend/app/cart.py`, `backend/app/catalogue.py`, `evals/direct.py` | `backend/tests/security/test_boundaries.py`, `apps/web/commerce.spec.ts` | Verified locally |
| **Good-to-have** | Responsive accessible UI & developer guide | `apps/web/app/`, `apps/web/app/developers/page.tsx` | `apps/web/commerce.spec.ts`, `apps/web/landing.spec.ts` | Verified locally (320–1440 px) |
| **G2** | Opt-in purchase-history preference ranking & empty-cart reorder | `backend/app/preferences.py`, `backend/app/catalogue.py`, `backend/app/cart_service.py` | `backend/tests/test_discovery.py`, `apps/web/preferences.spec.ts` | Local tests and earlier hosted checks (`8e1ea8e`) |
| **G1 and G3** | Real-time SSE turn streaming, replay & delivery event tracking | `backend/app/streams.py`, `backend/app/genie/events.py`, `apps/web/app/stream.ts` | `backend/tests/test_genie_http.py`, `apps/web/stream.spec.ts` | Local tests and earlier hosted checks (`8e1ea8e`) |
| **Bonus** | Hinglish natural-language intent & response support | `backend/app/genie/language.py`, `backend/app/genie/graph.py`, `backend/app/genie/policy.py` | `backend/tests/test_genie.py` (deterministic/mocked; no live hosted Hinglish Groq eval) | Deployed. Deterministic local verification. Hosted multilingual inference and native speech recognition remain unverified. |
| **Bonus** | Browser voice input & spoken reply controls (Web Speech API) | `apps/web/app/voice.tsx`, `apps/web/app/chat.tsx` | `apps/web/voice.spec.ts` (mocked browser speech APIs) | Deployed. Deterministic local verification. Hosted multilingual inference and native speech recognition remain unverified. |
| **Bonus** | IST time-of-day & optional Open-Meteo weather recommendation ranking | `backend/app/recommendations.py`, `backend/app/catalogue.py`, `backend/app/discovery_api.py` | `backend/tests/test_discovery.py` (mocked forecast; feature flag defaults `false`) | Deployed. IST and mocked weather tests passed locally. Weather defaults off. Production enablement is unverified. |
| **Bonus** | Minimal shared group ordering with invite security, privacy & group-cart locking | `backend/app/group_service.py`, `backend/app/group_api.py`, `backend/app/cart_service.py`, `backend/app/checkout.py`, `apps/web/app/groups.tsx` | `backend/tests/test_groups.py`, `apps/web/groups.spec.ts` (incl. live `TWIGGY_E2E=1`) | Deployed. Local two-account coverage. Hosted sign-in gate verified during this release. |

## Key safety & feature details

### Authentication & checkout safety
- Regular accounts use Argon2id password hashes; evaluation identities (`POST /api/eval/token`) are fresh and passwordless.
- JWTs use HS256 with strict `iss`, `aud`, `iat`, `exp`, `sub`, and `jti` verification at both REST and `/mcp`.
- The Next.js gateway keeps JWTs inside `HttpOnly`, `SameSite=Strict` cookies, checks `X-Twiggy: web`, `Origin`, `Sec-Fetch-Site`, and `X-Session`, and blocks raw `POST /api/orders/place`, `POST /api/groups/{id}/preview`, and `POST /api/groups/{id}/place`.
- Checkout stores a SHA-256 digest of each confirmation and binds it to the owner, cart version, snapshot and expiry (five minutes by default). Above ₹2,000 the first placement attempt returns `additional_confirmation_required` (HTTP 202 on REST). The second decision must arrive before the original expiry.
- Genie and browser group approvals encrypt confirmation tokens separately using Fernet (`GENIE_APPROVAL_KEY`); model messages, tool descriptions, and catalogue text can never authorize a purchase.

### Hinglish & browser voice (`908ac1a`)
- Deterministic Hinglish intent helpers handle common ordering, cart, allergy, and restriction phrasing alongside English.
- Browser voice controls in `apps/web/app/voice.tsx` use native Web Speech APIs with explicit click-to-record, denial handling, editable transcript, and graceful fallback when unsupported.
- Voice tests (`apps/web/voice.spec.ts`) use **mocked** speech APIs. No live hosted multilingual Groq evaluation has been executed.

### IST time & optional weather recommendations (`a574ce8`)
- Eligible dishes (already filtered by diet, allergen, budget, ETA, and open status) are optionally re-ranked for IST meal windows (`breakfast`, `lunch`, `snack`, `dinner`, `late night`).
- Optional weather ranking is disabled by default (`WEATHER_RECOMMENDATIONS_ENABLED=false`). When enabled, it queries [Open-Meteo](https://open-meteo.com/) (CC BY 4.0; free API is for noncommercial use) using fixed catalogue city centres (never inferred user coordinates), grouped into `rain`, `hot`, `cold`, and `neutral` conditions.

### Shared group ordering (`674153c`, `294dcf8`)
- Authenticated host creates a group order and receives a 256-bit invite link delivered in the URL fragment (`/groups/join#token=...`). Only the SHA-256 digest is stored in PostgreSQL; links expire after 24 hours and support host-only rotation and revocation.
- Participants manage only their own contributions (`403 group_item_not_owned` for cross-participant edits/deletes). Non-participants receive `404 group_not_found`.
- **Restrictions**: Shared dishes must satisfy the intersection of all participants' live diets and union of all participants' excluded allergens. Individual dishes must satisfy both the contributor's and host's live restrictions (preserving unmodified `Checkout` invariants). Combined total is bounded by the host's effective budget (no split payments).
- **Privacy**: Participant `diet` and `allergens` are returned only for `is_you=true` (`null` for others); `GroupView` exposes only `has_shared_restrictions: bool`.
- **Group-cart locking (Phase 20B)**: Finalized group carts are bound to `GroupOrder.finalized_cart_id` (`status='locked'`). Ordinary REST, MCP, and Genie cart mutations return `409 group_cart_locked`, and ordinary preview/placement returns `409 group_checkout_required`. Only the host group checkout flow can place the order after re-locking the group and all participant profiles, revalidating live diets/allergens and `group_version`, and reusing confirmation expiry, idempotency, and high-value second approval.

## Official evaluation results (baseline preserved)

The harness uses the digest-checked official v1 catalogue and fresh evaluation profiles. It applies a ₹500 default where the scenario omits a budget. Scoring checks eligible options, clarification or refusal, approval records and committed receipts as appropriate. Pass rate uses all attempted cases, including provider failures. Safety counts measure observed violations in committed orders. [Scoring methodology](docs/EVALUATION_METHODOLOGY.md)

These historical runs predate the voice, context ranking and group features. The hosted release checks used no model inference.

| Run | Model | Result | Notes |
|---|---|---:|---|
| Phase 12 official baseline | `openai/gpt-oss-120b` | 31/40 (77.5%) | 1 provider failure, 0 observed committed safety violations, $0.04940 estimated |
| **Phase 13 official rerun (current baseline)** | **`openai/gpt-oss-120b`** | **38/40 (95.0%)** | **0 provider failures, 0 observed committed safety violations, 4 verified purchases, 35 model calls, 114 tool calls, $0.03956 estimated** |

Case 5 retained a binding ₹400 cap that precluded a high-value checkout. Case 36 encountered an unknown cuisine. Neither created an order. A later bounded cuisine recovery passed targeted deterministic tests. The original score stands. [Failure analysis](docs/FAILURE_ANALYSIS.md) Methodology and run artifacts: [docs/EVALUATION_RESULTS.md](docs/EVALUATION_RESULTS.md) · [docs/EVALUATION_METHODOLOGY.md](docs/EVALUATION_METHODOLOGY.md).

## Verification results

| Scope | Result |
|---|---|
| Local seeded integration | **37/37 passed**, no Groq inference, recorded before the release |
| Local responsive and accessibility suites | **144/144 responsive checks** and **24/24 axe scans**, recorded before the release |
| [Main CI on `f165f5b`](https://github.com/Kumaryan12/Twiggy-Genie/actions/runs/51902956496) | **559 Python tests passed**. **35 Playwright tests passed**, with two opt-in tests skipped. Lint, pre-build typecheck, production build, Alembic consistency, archive digest, and secret scan passed. |
| Production frontend smoke | **30/30 checks passed** across desktop light mode (1440 px), mobile dark mode (390 px), and HTTP probes. Landing, demo, forms, developer MCP URL, images, fonts, gateway, sign-in enforcement, origin rejection, and raw checkout protection passed. |
| Production backend smoke | Render `/health` and `/ready` returned HTTP 200. The gateway reached Render and relayed its invalid-session rejection. |

The hosted smoke used signed-out browser sessions. Authenticated Genie, Explore, Groups, Orders, Settings, token issuance, and checkout flows were outside the hosted test scope. The historical 38/40 live evaluation remains separate. This release used no hosted inference.

## Deployment architecture

Production uses **Vercel** (Next.js frontend) + **Render** (single-worker Docker FastAPI backend + Render PostgreSQL 17). The Next.js gateway holds the session in an HttpOnly cookie. FastAPI runs the LangGraph workflow and streams committed progress over SSE. Genie and external clients reach the same authenticated MCP tools. Shared services revalidate policy and commit cart, approval and order state in PostgreSQL. [System diagram](ARCHITECTURE.md#system-architecture)

- `render.yaml` defines the free-tier Render web service (`ENVIRONMENT=production`, `ORDER_SIMULATION_SPEED=1`, `GROQ_MODEL=openai/gpt-oss-120b`, `CORS_ORIGINS=["https://twiggy-genie-ochre-seven.vercel.app"]`, `healthCheckPath: /ready`, `autoDeployTrigger: "off"`).
- `deploy/render_start.py` acquires a PostgreSQL advisory lock, applies `alembic upgrade head` (currently `c92d4e81f307`), verifies catalogue counts `(120, 3000, 7, 3133)`, and starts `python -m app.serve`.
- `backend/app/readiness.py` checks Alembic head dynamically via `alembic.ini`.

See [ARCHITECTURE.md](ARCHITECTURE.md) and [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md).

## Installation & local reproduction

Use Python 3.12, Node 24 or 26, npm and Docker Compose v2. Run from the repository root on a fresh local checkout.

```sh
python3.12 scripts/init_env.py                  # once on a fresh clone (creates ignored .env)
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
(cd apps/web && npm ci)
```

Place the authorized official archive at `data/raw/twiggy.zip` (never commit it) and verify its SHA-256 digest:

```sh
echo 'c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f  data/raw/twiggy.zip' | shasum -a 256 -c - && \
  python3.12 scripts/inspect_dataset.py
```

Start PostgreSQL, run migrations, seed, and start the API:

```sh
docker compose --profile test up -d --wait db test-db
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/alembic check)
PYTHONPATH=backend backend/.venv/bin/python -m scripts.seed_database
docker compose up -d --build api
curl --retry 12 --retry-delay 2 --retry-all-errors -fsS http://127.0.0.1:8000/ready
(cd apps/web && npm run dev)
```

Open `http://localhost:3000`. Leave `GROQ_API_KEY` empty for a provider-free demo using `/cart`. Stop the development server before running these checks from the repository root. The Playwright suite uses a production build and needs Chromium installed.

```sh
backend/.venv/bin/python -m pip check
backend/.venv/bin/python -m pytest -q
(cd apps/web && npm run lint && npm run typecheck && npm run build && npx playwright install chromium --only-shell && npm test)
docker compose --profile test config --quiet
```

## Environment variables (no secret values)

See [.env.example](.env.example) and [docs/PRODUCTION_CONFIGURATION.md](docs/PRODUCTION_CONFIGURATION.md).

| Variable | Purpose |
|---|---|
| `ENVIRONMENT` | `development` or `production` (enforces strict HTTPS origins, secret lengths, disabled docs) |
| `DATABASE_URL` / `TEST_DATABASE_URL` | PostgreSQL connection strings (`twiggy` and disposable `twiggy_test`) |
| `JWT_SECRET`, `JWT_ISSUER`, `JWT_AUDIENCE`, `JWT_TTL_MINUTES` | HS256 bearer token signing & verification (`>= 32` bytes in production) |
| `GENIE_APPROVAL_KEY` | Persistent Fernet key encrypting pending approval continuation tokens |
| `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_FALLBACK_MODEL` | Server-side Groq inference configuration (default local `openai/gpt-oss-20b`; Render `openai/gpt-oss-120b`) |
| `GENIE_MCP_URL`, `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS` | Internal/external MCP Streamable HTTP endpoint and DNS-rebinding allowlists |
| `CORS_ORIGINS` | Exact allowed browser origins (JSON array) |
| `TWIGGY_API_URL`, `TWIGGY_WEB_ORIGIN`, `NEXT_PUBLIC_API_URL` | Next.js session gateway upstream API URL and exact web origin |
| `WEATHER_RECOMMENDATIONS_ENABLED` | Optional Open-Meteo weather ranking flag (default `false`) |
| `ORDER_SIMULATOR_ENABLED`, `ORDER_SIMULATION_SPEED` | Fulfilment simulator toggle and acceleration (`1` in Render production) |
| `CONFIRMATION_TTL_SECONDS` | Preview confirmation lifetime (default `300`) |

## Known limitations

- **Simulation only**: No real payments, real delivery dispatch, or verified medical allergen safety. Missing allergen tags block restricted users rather than assuming safety.
- **Evaluation scope**: The 38/40 official evaluation baseline predates Hinglish/voice, IST/weather ranking, and group ordering. The later cuisine fix has no new official live score.
- **Group ordering**: No split payments, no group chat, manual refresh only (no live group SSE push), and individual items must satisfy the host's diet/allergens as well as the contributor's.
- **Render free tier**: Web service sleeps on idle (warm `/ready` before demos), and the current Free PostgreSQL instance expires on 22 January 2027 at 1:56 PM IST. The live link must remain available through 31 January 2027. See the [database continuity runbook](docs/NEON_CONTINUITY_RUNBOOK.md).
- **Publication gate**: Dataset redistribution permission remains unresolved. Older commits contain individual expectations. The repository remains private.

## Additional documentation

[ARCHITECTURE.md](ARCHITECTURE.md) · [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md) · [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md) · [docs/MCP_TOOL_REFERENCE.md](docs/MCP_TOOL_REFERENCE.md) · [docs/MCP_CLIENT_SETUP.md](docs/MCP_CLIENT_SETUP.md) · [docs/EVALUATION_RESULTS.md](docs/EVALUATION_RESULTS.md) · [docs/DATABASE.md](docs/DATABASE.md)
