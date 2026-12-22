# SSE event reference

Use a verified bearer on FastAPI. In the browser use the same-origin Next gateway with the HttpOnly session, X-Twiggy set to web, X-Session fingerprint and the existing Origin policy. The routes have the same paths on both. UUID path components are abbreviated below.

| Request | Success |
|---|---|
| POST /api/genie/conversations/{cid}/turns | 202 JSON with turn_id and state for new or repeated submissions |
| GET /api/genie/conversations/{cid}/turns/{tid} | 200 JSON with turn_id, state and sequence (last durable number) |
| GET /api/genie/conversations/{cid}/turns/{tid}/events | 200 text/event-stream with UTF-8 records |
| GET /api/orders/{oid}/events | 200 text/event-stream with committed history |
| GET /api/genie/conversations/{cid} | Existing detail plus turn_id and execution per message. Use this to resolve final replies and live pending_approval. |

POST uses application/json with the same [message and client_message_id](GENIE_API.md) limits. A changed body with the same ID conflicts. Resubmitting an identical body resolves the same turn without replaying commerce. States are running, completed, clarification, awaiting_approval, failed and interrupted. A completed turn retains its historical state after later decisions. Fresh conversation detail is authoritative for actions.

Both feeds accept optional `?after=N` (exclusive, zero by default) or `Last-Event-ID: <resource-uuid>:<sequence>`. Use one only. Decimal cursors are canonical nonnegative integers up to three digits. Wrong resource prefix, duplicate cursor or malformed input yields 422. Ahead-of-history yields 409. Authentication failure yields 401, invalid browser origin 403, missing or foreign resource 404, connection cap 429 and new asynchronous capacity exhaustion 503. During an open stream invalidated credentials end delivery. Subsequent requests reauthenticate.

## Framing

Each durable record has three newline-terminated fields and a blank line. The following is a schema illustration with placeholders.

```text
id: <uuid>:<sequence>
event: tool.started
data: {"type":"tool.started","sequence":2,"timestamp":"<UTC ISO timestamp>","payload":{"tool":"view_cart","label":"Checking your cart"},"id":"<uuid>:2","resource_id":"<uuid>"}

```

| Event | Payload |
|---|---|
| turn.started, model.started | Empty object |
| model.finished | duration_ms, including retries for that proposal |
| model.retry | delay_ms for bounded provider backoff |
| tool.started | tool and deterministic label |
| tool.completed, tool.failed | tool, label and measured duration_ms |
| cart.updated | version. Read current cart before rendering. |
| approval.required | kind of purchase, preference, cancel or clear. Fetch detail. |
| turn.completed | status of completed, clarification or awaiting_approval |
| turn.failed | status of stopped. Fetch controlled error and completed actions. |
| order.progress | event_id from order_events, status and effective_at. The envelope timestamp is recorded_at. |

A connected comment opens the response. Heartbeat comments occur approximately every ten seconds. A control event named end carries JSON with state and closes a finished feed. For orders this state is terminal. A gap emits reset with an empty object. Control records have no durable ID. An interrupted turn or pre-migration history can return just end. Refetch detail on completion, reset or uncertainty. A window closing without end is resumable. Ignore duplicates, reject gaps and never execute actions based on the stream.

There is no assistant.delta. Read validated text and recommendations at completion. Decisions occur after the graph stops. The independent decision POST returns awaiting_additional_approval with the distinct child resource or order_placed with the verified receipt. The browser never needs pending IDs in the journal. See the [decision contract](GENIE_APPROVAL_PROTOCOL.md).
