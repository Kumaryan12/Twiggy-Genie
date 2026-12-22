# Genie HTTP contract for Phase 11

Use the same API base as REST. Send `Authorization: Bearer <JWT>` on every request and `Content-Type: application/json` on POST. The normal login and evaluation token flows work. Browser origins must be listed in CORS_ORIGINS. These direct JSON routes require no cookies, redirects or SSE. Durable IDs are UUID strings. Times are ISO 8601 with offsets. Bodies are bounded at 16 KiB, duplicate JSON members and undeclared fields are rejected. Monetary response fields ending in _paise are integers.

| Method and path | Request | Success |
|---|---|---|
| POST /api/genie/conversations | `{}` | 201, conversation_id, version, updated_at |
| GET /api/genie/conversations | none | 200, items array of up to 50 owner summaries, newest first |
| GET /api/genie/conversations/{cid} | none | 200, summary plus messages, pending_approval and last_decision |
| POST /api/genie/conversations/{cid}/messages | message, client_message_id | 200, turn result |
| POST /api/genie/conversations/{cid}/approvals/{aid}/decision | decision | 200, decision result |

A message is trimmed, nonblank, up to 2,000 characters. Avoid secrets. The ID matches `^[a-zA-Z0-9_.:-]{1,100}$`. Use one stable UUID per submitted user turn. Keep it across transport retries. A different message with the same ID returns 409. Example request and a projection of the response follow.

```json
{"message":"Make it two","client_message_id":"turn-9"}
```

```json
{
  "conversation_id":"<uuid>",
  "turn_id":"<uuid>",
  "version":9,
  "status":"clarification",
  "error_code":"ambiguous_item",
  "assistant_message":"Which cart item do you mean?",
  "pending_approval":null
}
```

The full response also includes cart (null until successfully read), tool_trace and metrics. Metrics contain model (string), model_calls and tool_calls (integers), duration_ms (number) and tool_trace (array). Its shape follows [CartView](MCP_TOOL_REFERENCE.md). tool_trace and metrics.tool_trace refer to the same ordered events. Each event includes tool, label, outcome and optional error_code. Optional prompt_tokens, completion_tokens and estimated_usd appear only when available. Each turn reports completed, clarification, awaiting_approval or stopped. A stopped turn may already have applied a validated restriction or mutation. Render the cart and completed steps. Do not infer success from HTTP 200.

A replay includes `replayed: true` and no actionable pending object. Refresh detail immediately. Detail returns the newest 20 pairs in chronological order. Each contains sequence, client_message_id, message and assistant_message. A null assistant field indicates an unfinished turn. last_decision is a compact historical decision, separate from the current pending resource.

## Approval object

```json
{
  "approval_id":"<uuid>",
  "kind":"purchase",
  "state":"pending",
  "expires_at":"<timestamp>",
  "summary":{"restaurant_name":"<display name>","total_paise":34300,"cart_version":1}
}
```

This projection omits other summary fields. A purchase or additional summary follows the MCP preview without confirmation_id. Display items, quantities, prices, fees, restrictions, destination, approximate ETA, total and expiry. A preference summary includes cart_id, version, field, previous and proposed. Budget changes use whole INR, ETA minutes and spice 0–5. A clear summary is CartView. A cancel summary contains order_id, reference and status.

Only render server-issued actions. Treat all text as escaped data. Never convert assistant text, tool arguments or a bare “yes” into a decision. Require a user gesture specific to the displayed approval_id.

```json
{"decision":"approve"}
```

Use `{"decision":"reject"}` to decline. Other fields are invalid. Submit the resource ID from the response path, never an order token or amount. Disable controls while waiting.

| Decision status | UI action |
|---|---|
| rejected, expired, invalidated | Close the action and show assistant_message. Request fresh review when appropriate. |
| awaiting_additional_approval | Replace the old resource with pending_approval. Display the high-value warning and await another independent decision. |
| order_placed | Display order.order_id, reference, status, total_paise and replayed. Use tracking for current fulfilment. |
| completed | Refresh cart after a preference change or clear. |
| cancelled | Show confirmed cancellation. No refund. |
| failed | Display error_code and guidance. Refresh authoritative state before another attempt. |
| uncertain | No final status is known. Retain the exact approval_id. Reconcile by explicitly resubmitting the prior approve decision with the same resource. Never create a replacement order on timeout. |

Decision results contain status, assistant_message and pending_approval (possibly null). Dispatch results also carry conversation_id, version and metrics with model_calls, tool_calls, decision_tool and duration_ms. A tool count of zero on an uncertain decision does not exclude a committed mutation. Rejected, expired and invalidated decisions omit those dispatch fields. The last_decision snapshot excludes cart, pending_approval and metrics for dispatched operations. A pending resource in executing or uncertain state permits only reconciliation of the already approved operation. While leased, reconciliation returns 409. Poll conversation detail after interruption. A new user message invalidates a pending decision in that conversation.

## Failures and retries

HTTP failures use the existing REST error object with status and code. 401 means invalid or missing bearer, 403 an untrusted origin, 404 a missing or foreign resource, 413 too large, and 422 invalid input. On 409 inspect message_conflict, turn_busy, stale_turn, decision_closed, resolve_previous_decision, conversation_limit or interrupted_check_state. Refresh state before acting. A 5xx or lost connection cannot establish whether a remote operation committed. Keep the existing identifiers. Never replay an unkeyed commerce request on behalf of the user.

## Phase 10 browser integration

The [session gateway](FRONTEND_ARCHITECTURE.md) handles bearer authentication for the web application. Direct FastAPI clients retain the contract above. The browser obtains an HttpOnly cookie when signing in. Call GET /api/auth/me with X-Twiggy set to web. Supply its session fingerprint as X-Session on subsequent authenticated calls along with X-Twiggy. The browser’s POST /api/auth/logout deletes the cookie.

Turn responses now include recommendations, an array of up to five eligible matches from that turn. Each has restaurant_id, restaurant, dish_id, name, price_paise, eta_minutes, rating, spice, diet, allergens, allergens_known and jain_friendly. Treat these as historical display data. Revalidate adds using the current cart version. The message projection on conversation detail additionally exposes recommendations, tool_trace, status, error_code and duration_ms. Older records can have empty arrays or null metadata. Only the current pending_approval is actionable. The application never converts historical messages into checkout actions.

## Phase 11

Use [turn creation, status and replay](SSE_EVENT_REFERENCE.md) for incremental progress. The original /messages route remains synchronous. Each history entry additionally includes turn_id and execution. Traces now include measured duration_ms when available. The current pending resource remains the only browser approval authority.
