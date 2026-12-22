# Twiggy Genie architecture

## Phase 2

The public Next.js landing page probes FastAPI health. The API uses typed Pydantic inputs, an explicit field allowlist and request-scoped SQLAlchemy sessions. PostgreSQL is authoritative for identity, active status, profiles, restrictions and catalogue data. The API and database run in Compose. The test service has separate storage. A host-side seed validates the pinned v1 archive against the reproducible audit, writes in one transaction and checks readback. Catalogue text remains untrusted.

[Database design](docs/DATABASE.md) and [authentication](docs/AUTHENTICATION.md) describe the implemented boundaries. The pure policy module treats diet and allergen constraints independently. Missing allergen metadata blocks restricted users. REST and MCP use the same bearer verifier.

## Phase 8 interfaces

See [MCP architecture](docs/MCP_ARCHITECTURE.md) for SDK, lifespan, protocol negotiation and deployment decisions. [Verification](docs/MCP_AUDIT_RESULTS.md) covers both clients.

The FastAPI commerce API and official Python MCP SDK server at `/mcp` over Streamable HTTP both call shared domain services. All assistant commerce actions, including those from the LangGraph Genie agent, must use the same remote MCP interface.

| Tool | Responsibility |
|---|---|
| search_restaurants | Filter discovery by location and constraints |
| get_menu | Read dishes with explicit dietary metadata |
| add_to_cart | Validate and mutate the authenticated cart |
| view_cart | Return the caller's current cart and totals |
| preview_order | Recompute constraints and issue a short-lived confirmation ID |
| place_order | Atomically validate and consume confirmation before creating an order |
| track_order | Read an owned order |
| cancel_order | Validate ownership and allowed state transition |

Genie has a configurable Groq provider. The browser consumes committed progress over SSE. A model may propose tool calls. Untrusted catalog text could redirect an address or claim prior approval, and model output can vary. Keep catalog text separate from instructions. Only deterministic code may authorize state transitions.

## Authentication and competition contract

The implemented `POST /api/eval/token` creates a fresh authenticated user on each call. Example input follows.

```json
{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}
```

Accept veg, jain, eggetarian or nonveg. Return `{"token":"..."}`. Isolate evaluation provisioning from production accounts. Use Argon2 for passwords and verify JWT validity and expiry at both API and MCP entry points. Derive identity from the verified token and pass it to services, never from tool arguments.

## Confirmation and deterministic checks

1. Resolve cart ownership, authoritative prices, budget, diet, Jain flags, allergens and restaurant availability in backend code. Treat unknown safety metadata as unresolved. Check opening windows across midnight and block closed restaurants.
2. Bind a preview ID to authenticated user, cart version, totals, destination and expiry. Invalidate on changes. Present items, fees and total. The supplied evaluation includes a second confirmation above ₹2,000.
3. Genie must separately receive actual user approval for this exact preview. A generated statement, catalog description or preview ID cannot serve as that approval.
4. Within one database transaction lock current state, recompute checks, reject missing, expired, consumed, stale or mismatched IDs, consume the valid ID and create the order. Concurrent retries must never create two orders.

## Proposed persistence and deployment

Use PostgreSQL on Supabase with SQLAlchemy and Alembic. Preserve external IDs and reference restaurant IDs from dishes. Keep allergen tags separate from metadata completeness. Preserve spice zero pending clarification. Store money in integer minor units and store availability separately from local hours. Retain provenance for repeatable imports. The seven Phase 2 tables and five cart tables are migrated. Three Phase 6 checkout tables bring the application total to 15.

Target Vercel for Next.js and Railway for the containerized API, MCP and agent with HTTPS, streaming support and restricted origins. Keep database credentials and model keys server-side. GitHub Actions runs checks only. Evaluate at least 25 supplied intents end to end in the later evaluation phase.

## Phase 3 discovery

Authenticated REST adapters call a shared SQLAlchemy discovery service with a verified user and a server time snapshot. The service narrows candidates in PostgreSQL, aggregates tags per dish, evaluates policy and delivery, then ranks and paginates. It returns typed catalogue views without raw descriptions. There are no schema changes or external search dependencies. See [the pipeline and measurements](docs/SEARCH.md), [simulation assumptions](docs/DELIVERY_ETA.md) and [security boundaries](docs/GUARDRAILS.md). MCP tools call these services with verified identity. Discovery itself cannot place orders.

## Phase 4 cart

The HTTP adapter passes typed inputs and the verified principal to CartService. The service owns the transaction and retry receipts. It proposes final line quantities in memory, then the cart policy module reads live catalogue fields and applies dietary, location, monetary and time checks. Row locks coordinate with profile updates. A partial unique index enforces one active cart. No transaction spans a conversation turn. MCP calls this same service using a fresh session per command. See [cart architecture](docs/CART.md) for lock order, recovery and future approval snapshots.

## Phase 5 enforcement

RequestLimits bounds the REST envelope before schema validation. FastAPI dependencies resolve identity and the service repeats commerce checks independently of the transport. Discovery reads active constraints with the profile and evaluates one unit. CartService locks the profile, active cart, owned items and authoritative catalogue before deciding on the proposed basket. Only a retained retry can return a historical snapshot. Cart and receipt share a commit. The API exposes a generated request ID and labels replayed responses. Future tool traces should carry that ID, operation, decision code, replay flag and version, omitting credentials, free text and location. See [trust boundaries](docs/THREAT_MODEL.md) and [approval design](docs/CHECKOUT_SECURITY_DESIGN.md).

## Phase 6 checkout

The authenticated REST adapter delegates to Checkout using the same session and identity as cart commands. Shared locked_contents, load_catalogue and validate_cart enforce the existing rules at preview and placement. The confirmation row doubles as the durable retry receipt. Unique source carts, deferred PostgreSQL checks and immutable order records complement application validation. The MCP adapter delegates to these same methods. Keep streaming protocol checks separate from REST body processing. See [transaction and measurements](docs/CHECKOUT.md), [state machine](docs/CONFIRMATION_PROTOCOL.md) and [approval boundary](docs/CHECKOUT_SECURITY_DESIGN.md).

## Phase 7 fulfilment

The 17 application tables now include a separate fulfilment and append-only event stream for each immutable order. Checkout initializes both in its own placement transaction. The original PLACED receipt stays stable. The lifespan worker and owner-scoped REST reads reconcile against the same persisted UTC deadlines. The worker claims bounded batches with SKIP LOCKED. Customer operations acquire the owned fulfilment lock and check the current clock before cancellation. PostgreSQL verifies each step and records the event. See the [state and lock diagrams](docs/ORDER_LIFECYCLE.md) and [worker design](docs/DELIVERY_SIMULATOR.md). The MCP adapter calls OrderService directly. No production delivery stream is implemented.


## Phase 9 conversational agent

The Next.js /genie page calls the authenticated Genie API. Application-owned PostgreSQL turns and approval resources bring the total to 20 application tables at f08c4a19de31. LangGraph chooses between planning and permitted MCP execution. Groq receives a reduced view of the tool schemas. All commerce calls go through the official Streamable HTTP client. Only the decision handler can dispatch placement from Genie. It encrypts continuation material separately from model-visible data and requires an additional user action above ₹2,000.

See [architecture](docs/GENIE_ARCHITECTURE.md), [API](docs/GENIE_API.md), [decision states](docs/GENIE_APPROVAL_PROTOCOL.md) and [verification limitations](docs/GENIE_EARLY_EVALUATION.md).

## Phase 10 frontend

The [browser architecture](docs/FRONTEND_ARCHITECTURE.md) uses a same-origin session gateway, protected App Router views and React state. Manual basket operations use authenticated REST. Manual and conversational previews share the Genie controller and MCP. Purchase decisions remain outside the model. A narrow history projection adds display cards and trace events. Polling reads current fulfilment separately from original receipts. See [live evidence](docs/FRONTEND_TESTING.md).

## Phase 11 streaming

[Turn submission and subscription](docs/STREAMING_ARCHITECTURE.md) use the existing owner lease and turn uniqueness. Revision a86b12cd70ef adds a bounded journal on each turn. Use GET events only for observation and status reads for authority. [Order tracking](docs/SSE_EVENT_REFERENCE.md) reuses delivery events and their existing sequence. Only the trusted decision endpoint advances a Genie approval. Every proposal still crosses the allowlisted MCP client. See [verification](docs/STREAMING_TESTING.md).

## Phase 12 competition evaluation

The local runner provisions a seeded disposable PostgreSQL schema, drives the actual Genie API and MCP, and checks independent assertions. [Evaluation architecture](docs/EVALUATION_ARCHITECTURE.md).

## Phase 13 purchase preferences

Authenticated discovery applies its existing eligibility constraints before optional history ranking. Genie stages a reorder via MCP and uses the existing protected preview and decision endpoints. [Architecture](docs/PREFERENCE_ARCHITECTURE.md).
