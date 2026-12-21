# Twiggy Genie architecture

## Phase 1

The existing Twiggy workspace is the repository root to avoid a redundant nested clone. One FastAPI module handles configuration, logging, errors and health. The Next.js App Router serves a static page with a client-side health probe. The archive audit uses only the Python standard library. Add the proposed backend subpackages, Alembic migrations and eval directories with their first implementations to keep imports and ownership clear. Compose starts only the API because liveness has no database dependency.

## Future interfaces

The FastAPI commerce API and official Python MCP SDK server at `/mcp` over Streamable HTTP will both call shared domain services. All assistant commerce actions, including those from the LangGraph Genie agent, must use the same remote MCP interface.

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

Genie will stream progress via SSE and use a configurable model provider, initially Groq. A model may propose tool calls. Untrusted catalog text could redirect an address or claim prior approval, and model output can vary. Keep catalog text separate from instructions. Only deterministic code may authorize state transitions.

## Authentication and competition contract

Future `POST /api/eval/token` must create a fresh authenticated user on each call. Example input follows.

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

Use PostgreSQL on Supabase with SQLAlchemy and Alembic. Preserve external IDs and reference restaurant IDs from dishes. Keep allergen tags separate from metadata completeness. Preserve spice zero pending clarification. Store money in integer minor units and store availability separately from local hours. Retain provenance for repeatable imports. No schema has been finalized.

Target Vercel for Next.js and Railway for the containerized API, MCP and agent with HTTPS, streaming support and restricted origins. Keep database credentials and model keys server-side. GitHub Actions runs checks only. Evaluate at least 25 supplied intents end to end in the later evaluation phase.
