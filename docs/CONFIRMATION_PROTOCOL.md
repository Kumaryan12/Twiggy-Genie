# Confirmation protocol

## Normal sequence

```mermaid
sequenceDiagram
    participant H as Authenticated host
    participant S as Checkout
    participant P as PostgreSQL
    H->>S: preview_order()
    S->>P: Lock, validate, retire previous preview, store digest
    P-->>S: Commit
    S-->>H: Summary, opaque ID, expiry
    Note over H: Future trusted host must obtain explicit approval
    H->>S: place_order(confirmation_id)
    S->>P: Check owner, version, expiry, snapshot and current rules
    S->>P: Insert order and lines, seal receipt, convert cart
    P-->>S: Commit after integrity checks
    S-->>H: 200 PLACED
```

## Above ₹2,000

```mermaid
sequenceDiagram
    participant H as Authenticated host
    participant S as Checkout
    participant P as PostgreSQL
    H->>S: preview_order()
    S-->>H: Summary and first ID with high-value flag
    Note over H: Future trusted approval 1
    H->>S: place_order(first ID)
    S->>P: Revalidate, consume parent and issue one child atomically
    P-->>S: Commit without an order
    S-->>H: 202 additional_confirmation_required, new ID, same expiry
    Note over H: Future trusted approval 2
    H->>S: place_order(child ID)
    S->>P: Revalidate again and complete transaction
    S-->>H: 200 PLACED only after commit
```

## States

```mermaid
stateDiagram-v2
    [*] --> Ordinary: successful preview
    Ordinary --> Spent: valid ordinary placement
    Ordinary --> Challenged: above threshold
    Challenged --> Continuation: issue unique child in same commit
    Continuation --> Spent: valid second placement
    Ordinary --> Invalidated: newer preview
    Continuation --> Invalidated: newer preview or keyed parent retry
    Ordinary --> Expired: deadline
    Continuation --> Expired: original deadline
    Spent --> [*]
    Invalidated --> [*]
    Expired --> [*]
```

Challenged describes the consumed parent. Continuation describes a separate child record. Expiry is evaluated by the server, without a cleanup job. A mismatched current basket is refused at validation. Only supersession or an explicit restart retires an outstanding ID in storage. Failed ordinary validation leaves the authorization unspent. A cart version change persists even if the user edits back. External changes are compared by current values, so reverting them exactly before expiry can restore a match.

## Identifiers and retry semantics

Each successful issuance uses Python secrets.token_urlsafe(32), giving 32 independent random bytes before URL-safe encoding. Only the SHA-256 digest is saved, with a global uniqueness constraint. The signed-in owner and digest must both match. Pass the raw value exclusively in the request body from the previous authorized response. Never put it in a URL, trace, log, analytics payload, report or source file. The request ID is unrelated and safe for correlation. A response uses Cache-Control no-store.

The configured CONFIRMATION_TTL_SECONDS defaults to 300 and permits 1 through 1,800 seconds. These are local engineering choices. UTC is used on the wire. Server time at or after expiry fails, including after lock waits. The child inherits the original deadline. A successful fresh preview always supersedes any pending stage and starts from the ordinary stage.

Situation | Result and next action
---|---
Missing confirmation field | 422 confirmation_required. Preview before placing
Malformed body, unsupported fields or fake approval | 422 invalid_input. Correct the request
Foreign or unknown identifier | 404 confirmation_not_found. Use the authenticated owner's preview
Superseded, expired or changed | 409 confirmation_invalidated, confirmation_expired, confirmation_cart_changed or confirmation_snapshot_changed. Obtain a new preview and new approval
Invalid basket | 409 with the specific violation. Refresh and repair before preview
Repeated completed placement with original key and ID | 200 historical PLACED and Idempotency-Replayed true, even after expiry. No new effect
Consumed ID with missing or different key | 409 confirmation_already_used. Never infer a new order
Same owner's used key and different ID | 409 idempotency_conflict. Use a different key for each stage
Lost 202 and matching keyed retry | Invalidate the outstanding child, commit that retirement and return 409 confirmation_already_used with next_action preview_order. Restart both approvals
Unkeyed retry of parent | 409 confirmation_already_used. A new preview invalidates the earlier continuation
Database conflict | 503 transaction_conflict for recognized transient SQL states. Reconcile using the same placement ID and key. No automatic unkeyed replay

Only place accepts a retry key as a command input. Preview always issues fresh material. The optional Idempotency-Key uses 1–128 letters, digits or dot, underscore, colon and hyphen. It is digested, unique per owner across checkout stages, and stored on successful consumption. Failed writes roll back the key. Replaying a parent after its child completed cannot undo that order. If a final response was lost, retry the final ID and final key.

History remains in PostgreSQL independently of cart receipt eviction. The unique source cart guarantees at most one order even without any retry key. The protocol offers no exactly-once network delivery guarantee. There is no automatic disposal of expired records yet.
