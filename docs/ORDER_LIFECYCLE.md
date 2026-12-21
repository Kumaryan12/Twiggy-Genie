# Phase 7 order lifecycle

## Scope and source evidence

The supplied brief requires owner-scoped track_order and cancel_order services. The v1 README defines ETA as preparation plus travel, prohibits closed venues from accepting orders and treats catalogue text as data. Review of all 40 sample intents found expectations for diet, allergens, spending, confirmation, clarification, refusals and injection handling. None defines a tracking payload, courier phases, cutoff, refund or simulator rate. The state names and progression below follow the Phase 7 request. The cutoff, reason length, UUID routing, timing fractions, speed and pagination are implementation decisions. No payment, refund, live courier location, MCP transport or human approval channel is involved.

## State machine

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> ACCEPTED
    ACCEPTED --> PREPARING
    PREPARING --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED
    PLACED --> CANCELLED
    ACCEPTED --> CANCELLED
    DELIVERED --> [*]
    CANCELLED --> [*]
```

The immutable purchase always says PLACED. A new fulfilment starts with version 1. Each committed step increments that number once and appends the event with the same sequence. There is no status assignment API. A single reconciliation can cross four overdue boundaries. Events retain each intermediate step even when deadlines coincide. Neither terminal state can progress.

A customer may cancel before preparation begins. The simulated kitchen is treated as committed at the preparation boundary. Server time at or after that deadline closes cancellation. A worker delay cannot extend it. An accepted cancellation retains the purchase, confirmation history, original schedule and converted cart. No items return to a cart. A repeat returns the original cancelled result, including the original reason, without another event.

## Authenticated REST

Use a bearer token on every route. Use the order UUID returned by placement. A display reference is insufficient. Missing or inactive credentials fail with 401. A missing or foreign UUID yields the same 404 order_not_found. Invalid UUIDs, duplicate scalar arguments, unsupported fields, fake time and status assignments produce controlled validation errors. The static POST routes for preview and placement remain registered first.

Method and path | Request | Successful result
---|---|---
GET /api/orders | Optional page (1–10000, default 1) and page_size (1–50, default 10) | 200 with items, page, page_size and has_more
GET /api/orders/{order_id} | No query or body | 200 with purchase and fulfilment
GET /api/orders/{order_id}/track | No query or body | 200 Tracking
POST /api/orders/{order_id}/cancel | Optional JSON object such as `{"reason":"Changed my mind"}` | 200 Tracking in CANCELLED, also on repeat

Cancellation accepts an omitted reason or null. A supplied string is trimmed and validated as 1–240 characters without embedded ASCII controls. Treat the reason and all names as private untrusted text. Late cancellation returns 409 cancellation_closed with current_status and next_action track_order. Any overdue progression is committed even when the requested cancellation is denied.

History sorts by original creation time descending then UUID descending. Each item has the detail shape. The limited ID subquery keeps skipped rows out of the lock set. At most one lookahead row is locked beyond a page. Pagination is deterministic for a fixed set of orders. A new purchase between page requests can shift offsets.

Purchase is the Phase 6 owner-facing Placed summary reconstructed from frozen data. Internal snapshot fields such as precise coordinates remain private. Tracking contains order_id, reference, restaurant_id, restaurant_name, placed_at, status, version, timeline, original_eta_minutes, estimated_completion_at, remaining_simulated_seconds, remaining_wall_seconds, simulation_speed, accelerated, simulated, can_cancel, terminal and cancelled_at. The original projected completion remains visible for cancelled orders for historical comparison. Their remaining estimates are null. Delivery yields zero. Timeline entries include stable UUID id, sequence, previous_status, status, event_type, source, effective_at, recorded_at and optional reason.

## Locking and recovery

```mermaid
sequenceDiagram
    participant C as Authenticated client
    participant S as OrderService
    participant P as PostgreSQL
    participant W as Simulator
    C->>S: Cancel owned order
    S->>P: Owner join and lock fulfilment
    W->>P: Claim due rows with SKIP LOCKED
    P-->>W: Other available rows
    S->>S: Read clock after lock
    loop Each overdue step
        S->>P: Update state and append event via trigger
    end
    alt PLACED or ACCEPTED
        S->>P: Cancel and clear deadline
    else Already cancelled
        S->>S: Reuse stored result
    else Preparation has started
        S->>S: Mark request too late
    end
    S->>P: Commit valid effects
    S-->>C: Tracking or 409 cutoff
```

Checkout retains the Phase 6 lock order and inserts its own new fulfilment before the same commit. Completed placement retries return immutable PLACED history without initializing anything. Readers and cancellers lock only owned fulfilments, in the same order for multi-row reads. They never take cart or catalogue locks afterward. A worker skips locked rows. All paths call reconcile_order with a server clock. Reading history can persist due transitions and requires a writable connection. No lock spans client interaction. A failed flush or commit rolls back the entire command.

## Shared Phase 8 interfaces

Import OrderService from backend/app/orders.py. Construct `OrderService(db: Session, user: User, clock=utc_now)` from a fresh request-scoped SQLAlchemy session and the verified active subject. The optional clock is a server dependency for tests. Never expose it through tools. The service owns commit and rollback. The future adapter must authenticate first and validate typed arguments, preserve domain error codes and avoid logging credentials, addresses, reasons or raw result bodies.

- `track_order(order_id: UUID) -> Tracking`
- `cancel_order(order_id: UUID, reason: str | None = None) -> Tracking`
- `get_order(order_id: UUID) -> Details`
- `list_orders(page: int = 1, page_size: int = 10) -> History`

Only the first two correspond to mandatory future tools. The internal functions initialize(db, order), reconcile_order(db, state, instant) and reconcile_due_orders(db, instant, batch_size) in fulfilment.py require a caller-managed transaction. They are never public tool inputs.

## Future event streaming

Start with an authenticated tracking snapshot and its version. On reconnect validate the subject and order again. Resume from a validated sequence using an owner join and sequence greater than the last committed value. Fetch in sequence order, deduplicate by order and sequence, send only committed events and close after the terminal event. Recheck authentication on reconnect or expiration. Never keep a row lock open across a network stream. Polling is the current integration.
