# Twiggy Genie architecture

Twiggy Genie separates untrusted natural-language planning from deterministic commerce enforcement. Every state-changing ordering operation passes through authenticated domain services backed by PostgreSQL 17.

The [release checklist](docs/RELEASE_CHECKLIST.md) records the deployed frontend and backend revisions. Alembic head `c92d4e81f307` defines 24 application tables.

## System architecture

```mermaid
flowchart LR
    Browser["User Browser (Desktop / Mobile / Web Speech API)"]
    Vercel["Vercel Next.js App Router + Session Gateway"]
    API["Render FastAPI Single Worker"]
    MCP["Authenticated /mcp Streamable HTTP (16 tools)"]
    LangGraph["LangGraph Genie Agent + Hinglish Helpers"]
    Groq["Groq Inference (openai/gpt-oss-120b)"]
    Approval["Independent Approval Controller (Fernet Vault)"]
    Services["Shared Domain Services (Discovery / Cart / Checkout / Order / Group)"]
    PG["Render PostgreSQL 17 (24 tables, Alembic c92d4e81f307)"]
    Weather["Open-Meteo API (optional, default off)"]
    ExtMCP["External MCP Client (e.g. Inspector)"]

    Browser -->|"HTTPS + HttpOnly cookie"| Vercel
    Vercel -->|"Bearer JWT + allowlisted routes + SSE"| API
    ExtMCP -->|"Bearer JWT"| MCP
    API --> LangGraph
    LangGraph -->|"Bounded proposals"| Groq
    LangGraph -->|"Authenticated Streamable HTTP"| MCP
    MCP --> Services
    API --> Services
    API --> Approval
    Approval -->|"Genie placement after approval"| MCP
    Approval -->|"Group checkout after approval"| Services
    Services --> PG
    Services -.->|"If WEATHER_RECOMMENDATIONS_ENABLED=true"| Weather
```

## Components

### 1. Frontend & secure session gateway (Vercel / Next.js)
- Serves landing, `/genie`, `/explore`, `/restaurants/[id]`, `/groups`, `/groups/join`, `/groups/[id]`, `/orders`, `/orders/[id]`, `/settings`, and `/developers`.
- Browser JWTs live exclusively inside `HttpOnly`, `SameSite=Strict` cookies (`twiggy_session`).
- `apps/web/app/api/[...path]/route.ts` enforces method/path regex allowlists, `X-Twiggy: web`, exact `Origin`, `Sec-Fetch-Site: same-origin`, `X-Session` SHA-256 session binding, and 16 KB JSON body caps.
- Raw checkout placement (`POST /api/orders/place`, `POST /api/groups/{id}/preview`, `POST /api/groups/{id}/place`) is intentionally excluded from the browser gateway.
- Optional browser voice controls (`apps/web/app/voice.tsx`) run strictly client-side via Web Speech APIs with explicit click-to-record, denial handling, editable transcript, and graceful fallback.

### 2. Backend API, auth & deployment (Render / FastAPI)
- Single persistent worker launched by `deploy/render_start.py`, which acquires PostgreSQL advisory lock `73413798548679301`, runs `alembic upgrade head`, verifies catalogue counts `(120, 3000, 7, 3133)`, and execs `python -m app.serve`.
- `GET /ready` dynamically checks `alembic_version == expected_revision()` (from `alembic.ini`) and exact catalogue counts.
- `RequestLimits` bounds query length, body size (16 KB), duplicate keys, NUL bytes, and non-finite floats before Pydantic validation.
- HS256 JWT authentication validates `iss`, `aud`, `iat`, `exp`, `sub`, `jti`, and live `users.active` status at both REST and `/mcp`. Passwords use Argon2id; evaluation identities (`POST /api/eval/token`) are fresh and passwordless.

### 3. Authenticated MCP Streamable HTTP (`/mcp`)
- Exact `/mcp` ASGI boundary (`backend/app/mcp_server.py`) runs stateless Streamable HTTP with `TransportSecurityMiddleware` DNS/origin checks and per-request Bearer token verification.
- Exposes **16** static, closed-schema (`additionalProperties: false`) tools in `backend/app/mcp_tools.py`:
  `search_restaurants`, `get_menu`, `get_dish`, `add_to_cart`, `reorder_last`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`, `update_cart_item`, `remove_cart_item`, `swap_cart_item`, `clear_cart`, `update_cart_constraints`, `list_orders`.
- Each tool call runs with a fresh SQLAlchemy session inside a bounded worker thread and delegates solely to allowlisted domain services.

### 4. LangGraph Genie agent & Groq inference
- `backend/app/genie/` runs a bounded LangGraph loop with `groq_model` (`openai/gpt-oss-120b` in Render production; `openai/gpt-oss-20b` default local config), call/token/time caps, and deterministic Hinglish intent handling (`backend/app/genie/language.py`).
- All Genie commerce calls cross the authenticated `/mcp` Streamable HTTP client (`backend/app/genie/client.py`).
- `place_order` is excluded from model-selectable tool schemas; only the trusted decision endpoint dispatches placement after an explicit user click.

### 5. Deterministic guardrails & preference/context ranking
- **Hard policy (`backend/app/policy.py`, `catalogue.py`, `cart.py`)**: Catalogue descriptions are excluded from discovery queries and model-visible payloads. Diet (`jain`, `veg`, `eggetarian`, `nonveg`), allergen exclusions, missing allergen metadata (`allergens_known=false` blocks restricted users), spice range, ETA limit, budget ceiling, and IST restaurant opening hours (including overnight windows) are enforced before ranking.
- **Monotonic cart constraints**: Temporary order restrictions tighten only; relaxing one reviewed non-health limit requires an explicit owner-bound `preference` approval.
- **Opt-in preference learning (`backend/app/preferences.py`)**: Only delivered receipts owned by the authenticated user feed ranking signals when `personalization_enabled=true`. Reorder copies a compatible meal into an empty version-bound cart for fresh price validation and approval.
- **IST & optional weather ranking (`backend/app/recommendations.py`)**: Re-ranks **already-eligible** dishes using IST meal windows and, only when `WEATHER_RECOMMENDATIONS_ENABLED=true`, Open-Meteo (CC BY 4.0) forecasts keyed to fixed catalogue city centres (`rain`, `hot`, `cold`, `neutral`).

### 6. Independent approval controller & checkout
- Preview (`Checkout.preview_order`) creates a 5-minute confirmation token (`secrets.token_urlsafe(32)`), persists only its SHA-256 `token_digest` plus `snapshot_digest` bound to user, cart ID, cart version, totals, destination, and metadata, and supersedes prior live confirmations.
- Above ₹2,000, the first valid submission consumes the parent confirmation and returns HTTP `202` (`additional_confirmation_required`) with a child confirmation expiring at the original deadline. No order exists until the second independent decision succeeds.
- In browser flows (`genie_approvals` and `group_approvals`), confirmation tokens are encrypted server-side with Fernet (`GENIE_APPROVAL_KEY`) and never transmitted to the browser.

### 7. Shared group ordering & group-cart locking (Phase 20 / 20B)
- Separate minimal tables (`group_orders`, `group_participants`, `group_items`, `group_approvals`) preserve existing `carts`, `orders`, and `order_confirmations` schemas unchanged.
- Invite tokens use 256-bit randomness, stored strictly as SHA-256 digests with 24-hour expiry, rotation, and revocation; links use URL fragments (`/groups/join#token=...`).
- **Restriction policy**: Shared dishes must satisfy the intersection of all participants' live diets and union of all participants' excluded allergens. Individual dishes must satisfy both the contributor's and host's live restrictions (preserving unmodified `Checkout` invariants). Combined total is capped by the host's effective budget.
- **Privacy**: `ParticipantView` returns `diet` and `allergens` only for `is_you=true` (`null` for others); `GroupView` exposes only `has_shared_restrictions: bool`.
- **Group-cart locking**: Finalizing merges `group_items` into the host's empty active `Cart` and sets `group_orders.status = 'locked'`, `finalized_cart_id = cart.id`. While locked:
  - `CartService._command` rejects all mutating cart ops (`op != "view"`) with `409 group_cart_locked`.
  - `Checkout._resolve(..., allow_group=False)` rejects ordinary REST, MCP, and Genie preview/placement with `409 group_checkout_required`.
  - Only `GroupService._run_checkout` calls `Checkout._resolve(..., allow_group=True)` after verifying host role, group version, live participant profiles, and exact aggregated cart contents.
- **Deadlock-free lock ordering**: `GroupService` locks `group_orders` → sorted `user_profiles` → `carts` → `cart_items` → catalogue → `order_confirmations`. `CartService` and `Checkout` lock `user_profiles` → `carts` and perform a plain `SELECT` on `group_orders`, preventing cycles.

### 8. SSE streaming, replay & delivery simulator
- Turn execution (`POST /api/genie/conversations/{cid}/turns`) persists a bounded JSONB event journal (`genie_turns.events`) under an owner lease and returns `202`. `GET .../events` is observational-only with cursor replay (`Last-Event-ID`).
- Fulfilment (`order_fulfilments`, `order_events`) tracks immutable `PLACED` orders through `ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` (or `CANCELLED` before `PREPARING`) using persisted UTC deadlines and `SKIP LOCKED` background reconciliation.

## Checkout & approval sequence diagram

```mermaid
sequenceDiagram
    actor User as Host / User
    participant Web as Next.js Gateway
    participant API as FastAPI / GroupService
    participant MCP as /mcp (16 tools)
    participant Vault as Approval Vault (Fernet)
    participant DB as PostgreSQL 17

    Note over User,DB: Single-user Genie checkout (similar flow for group checkout via /groups/{id}/review & /decision)
    User->>Web: Request preview ("Review my basket")
    Web->>API: POST /api/genie/conversations/{cid}/turns
    API->>MCP: preview_order (Bearer JWT)
    MCP->>DB: Lock profile + cart + catalogue, validate rules
    DB-->>MCP: Save order_confirmations (SHA-256 digest, 5m TTL)
    MCP-->>API: Preview + private confirmation_id
    API->>Vault: Encrypt confirmation_id into genie_approvals
    API-->>Web: Pending approval summary (no raw confirmation_id)
    Web-->>User: Show bill summary & Approve/Reject dialog

    User->>Web: Explicit click: Approve
    Web->>API: POST .../approvals/{aid}/decision {"decision":"approve"}
    API->>Vault: Decrypt confirmation_id server-side
    API->>MCP: place_order (confirmation_id, idempotency_key)
    MCP->>DB: Re-lock & revalidate state, consume confirmation
    alt Total <= INR 2,000
        DB-->>MCP: Create immutable PLACED order + fulfilment + event
        MCP-->>API: PLACED receipt
        API-->>Web: order_placed (order_id, reference)
    else Total > INR 2,000 (first approval)
        DB-->>MCP: Consume parent, issue child confirmation (original expiry)
        MCP-->>API: additional_confirmation_required
        API->>Vault: Encrypt child into new pending approval
        API-->>Web: awaiting_additional_approval (no order yet)
        User->>Web: Second independent click: Approve
        Web->>API: POST .../approvals/{child_id}/decision
        API->>MCP: place_order (child confirmation_id, new key)
        MCP->>DB: Revalidate & commit PLACED order
        MCP-->>API: PLACED receipt
        API-->>Web: order_placed
    end
```

## Database schema (`c92d4e81f307`, 24 application tables)

| Domain | Tables |
|---|---|
| Identity & catalogue (7) | `users`, `user_profiles`, `user_allergens`, `restaurants`, `dishes`, `allergens`, `dish_allergens` |
| Persistent cart (5) | `carts`, `cart_items`, `cart_constraints`, `cart_allergens`, `cart_retries` |
| Checkout & orders (3) | `orders`, `order_items`, `order_confirmations` |
| Fulfilment simulator (2) | `order_fulfilments`, `order_events` |
| Genie & streaming (3) | `genie_conversations`, `genie_turns`, `genie_approvals` |
| Group ordering (4) | `group_orders`, `group_participants`, `group_items`, `group_approvals` |

See [docs/DATABASE.md](docs/DATABASE.md) for constraints, indexes, and ER details.
