# Trusted decisions in Genie

Only the authenticated decision handler invokes the privileged dispatcher. A model proposal for place_order fails the executable allowlist. The Groq schema list excludes it. A preview terminates the graph. The raw token is removed from the public result and encrypted separately. A later message never approves it. The minimal browser client uses explicit buttons bound to a displayed approval UUID.

## Ordinary purchase

```mermaid
sequenceDiagram
  participant U as Signed-in user
  participant G as Genie controller
  participant S as Approval store
  participant M as MCP checkout
  U->>G: Request preview
  G->>M: preview_order with expected version
  M-->>G: Authoritative summary and private token
  G->>S: Save pending summary and encrypted token
  G-->>U: Review summary, expiry and approval ID
  U->>G: Click approve for this ID
  G->>S: Check owner, chat, state and time, commit claim
  G->>M: place_order with private token and durable key
  M-->>G: Verified PLACED receipt
  G->>S: Complete claim, discard encrypted token
  G-->>U: Order reference and total
```

## Totals strictly above ₹2,000

```mermaid
sequenceDiagram
  participant U as Signed-in user
  participant G as Genie controller
  participant M as MCP checkout
  G-->>U: Present preview A and total
  U->>G: Approve A
  G->>M: Submit parent using key A
  M-->>G: Additional confirmation, no order
  G->>G: Close A, encrypt child and issue B
  G-->>U: Show warning and exact amount again
  U->>G: Approve B independently
  G->>M: Submit child using distinct key B
  M-->>G: PLACED after live revalidation
  G-->>U: Actual receipt
```

The first-stage challenge must indicate order_created false, no order_id and the original expiry. The application verifies cart, version, lines, restaurant and total against the saved summary. Tests independently checked database order counts. A high-value receipt cannot be reported by Genie from the parent stage. No automatic child submission takes place. A lost first challenge requires re-preview and two new decisions. Expiration is five minutes by default and the child does not extend it.

## State and recovery

| Transition | Enforcement |
|---|---|
| Idle → preparing | A short lease is committed before external work. |
| Preparing → pending | Review is stored only after a successful preview or a validated non-purchase request. |
| Pending → rejected, expired or invalidated | Discard protected material. A new message, superseding preview or unavailable encryption key closes the old review. |
| Pending → executing | Lock owner and approval, check binding and time, claim once, commit, then call MCP. |
| Executing → completed | Save the verified receipt or challenge. Child creation shares the settlement transaction. |
| Executing → failed | The domain rejects stale, foreign, mismatched, invalid or late operations. |
| Executing → uncertain | A transport interruption or unverified response leaves the decision recoverable. |
| Uncertain or abandoned execution → executing | Explicit reconciliation uses the same identity, protected material and execution key. Active leases block simultaneous submissions. |

Checkout owns expiry, active-cart versions, original snapshot, ownership, current prices, availability, restrictions and consumption. Its durable keyed final retry recovers the same receipt even after conversion. After a lost high-value challenge, repeating the parent's key can retire the child and return confirmation_already_used. Check history, then request a fresh preview. During ambiguous failures, never presume a refund, failure or placement.

## Key management

Each approval has a random execution UUID independent of its public ID. The store uses Fernet authenticated encryption with GENIE_APPROVAL_KEY. This key must be independent of the JWT secret. scripts/init_env.py generates one for fresh environments. For an existing local .env, the following one-time command populates only a missing or blank entry. Keep shell tracing off and never print or commit the result.

```sh
backend/.venv/bin/python - <<'PY'
from pathlib import Path
from cryptography.fernet import Fernet
from dotenv import dotenv_values, set_key
path = Path(".env")
assert path.is_file() and not dotenv_values(path).get("GENIE_APPROVAL_KEY")
set_key(str(path), "GENIE_APPROVAL_KEY", Fernet.generate_key().decode(), quote_mode="never")
PY
ORDER_SIMULATION_SPEED=1 docker compose up -d --force-recreate api
```

An empty key selects a random process key. That configuration only supports a single process. After restart an unreadable pending purchase fails closed on claim. Check recent orders for unresolved prior executions. A persistent shared key is needed for restart recovery and multiple replicas. Rotation needs an operational plan for outstanding decisions. Encrypted bytes are cleared when decisions close. No scheduled purge currently removes abandoned rows.

## Other sensitive operations

Clear and cancel require explicit shopping intent followed by a bound decision. A preference proposal can only originate from user text. It names one field, previous and proposed values, owner, conversation, cart, revision and expiration. The decision dispatches the existing update_cart_constraints tool. Under the profile and cart locks CartService checks the private execution UUID against an executing, unexpired row and validates the exact patch. It replaces that one temporary cap, reapplies ordinary tightening and revalidates the cart. A changed version makes earlier previews unusable. The reserved internal key format does not authorize a change without the database claim.

The only adjustable fields are max_total within the saved budget, max_eta, min_spice and max_spice. Health exclusions and saved diet stay protected. Clearing retains restrictions. No spending grant exists. The sample ₹400 profile cannot buy a ₹2,000-plus basket, regardless of extra approval. A separately funded profile exercises both stages.

An authenticated decision records which account acted. It cannot prove a human was present. A stolen JWT, compromised host or malicious independent MCP client remains outside this guarantee.
