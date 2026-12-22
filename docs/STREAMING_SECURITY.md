# Streaming security and failure recovery

## Principal and scope

The browser sends no bearer to JavaScript. [Gateway](../apps/web/app/api/%5B...path%5D/route.ts) checks the session binding, custom client header and Fetch Metadata. Writes require the expected Origin. The same small method and route allowlist explicitly adds turn submission, status and both event resources. Raw placement remains inaccessible. Redirects fail. Logout clears the cookie and announces logout to other same-origin tabs. The tabs unmount observers. BroadcastChannel is a convenience, never an authentication mechanism.

FastAPI authenticates the subject before returning a stream. Each short database read revalidates the bearer and active account. Turn reads require conversation ownership and membership. An order event query joins the authenticated owner's order. Guessing a UUID or modifying a cursor cannot change that scope. SSE IDs are cursors and cannot authorize a decision. Neither URLs nor event records contain bearer or confirmation material. The existing self-contained JWT can survive logout until expiry outside the browser session. An already compromised client remains a risk.

## Event integrity

The [journal schema](../backend/app/genie/events.py) rejects extra fields, arbitrary types and untrusted tool labels. Labels come from a fixed registry. A legacy generic label remains readable for four cart operations recorded during the rollout. Payloads exclude names, addresses, text, tool inputs, model internals, exception strings and confirmation data. Approval signals only identify a kind. The order projection omits cancellation reasons. React escapes separate final text and menu data. No user or model content becomes an event name. An approval card can originate only in the current server resource. Clicking a button explicitly submits one decision. Duplicate or expired resources remain subject to the existing lock and ownership checks.

A turn holds at most 128 records and 65,536 serialized bytes, checked by PostgreSQL. Frames cap serialized JSON at 1,024 characters with ASCII escaping. A conversation accepts at most 500 revisions under existing policy. Journals share the turn lifetime. Historical delivery events stay with their orders. No event compaction or silent truncation is used. Deleted resources return 404. An out-of-range cursor requires a snapshot refresh. Overall account storage remains subject to future retention policy. Database permissions, backups and access logging require operational controls.

## Failure matrix

| Situation | Response |
|---|---|
| Browser closes during an action | Worker continues independently. Reload reads committed state and can resubscribe. |
| Lost submission acknowledgment | Explicit retry uses the original client message ID. Same message resolves the original turn. Different text conflicts. |
| MCP commits and event persistence fails | There is no distributed atomic commit. Stop the turn, refresh basket and orders. Never infer rollback from a missing event. Keyed cart writes derive their key from the turn and action index. No automatic graph replay. |
| Worker killed | After the account lease expires the unresolved turn reads interrupted. The client asks for verification. A later claim fences stale writes. |
| Preview commit fails | Local resource and terminal signal roll back together. A backend preview alone cannot issue an approval click. |
| Lost placement reply | Refresh detail, reconcile the same approved operation through the existing private execution key, and check order history. A fresh preview may be needed after a lost challenge. |
| Replayed approval signal | Re-read current pending_approval. No execution from historical data. An expired resource does not become actionable again. |
| SSE disconnect | Resume GET with exclusive cursor. Fallback uses authenticated status or order reads. No automatic POST. |

Each process limits streams to six per user and 96 in total. Backpressure limits the generator to one bounded snapshot and one outstanding send. The normal lifetime is 45 seconds and the ASGI response has a 55-second outer deadline. Cancellation releases the slot. The proxy has a 70-second deadline. Stream readers use their own timeout and at most 120 connection attempts, with delay capped at ten seconds. Hidden-page order fallback reads are skipped. Per-process limits are not a distributed quota. A sustained outage can require manual refresh. No proxy outside loopback was tested.

The independent Fernet key was absent at preflight and was generated once with the [documented local workflow](GENIE_APPROVAL_PROTOCOL.md). No existing key was rotated. All replicas must share it. Old ciphertext created under a previous ephemeral key cannot be recovered with the new key.
