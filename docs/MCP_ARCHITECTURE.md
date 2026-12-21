# MCP architecture and SDK decision

## Runtime

```mermaid
flowchart TD
  A[Inspector or Python Client] -->|Streamable HTTP /mcp| B[FastAPI ASGI boundary]
  B --> C[Host, Origin and bearer checks]
  C --> D[Bounded JSON replay]
  D --> E[Official SDK transport and protocol dispatcher]
  E --> F[Closed tool schema and allowlist]
  F --> G[AnyIO worker and fresh SQLAlchemy session]
  G --> H[Domain policy and transaction]
  H --> I[(PostgreSQL)]
  J[Lifespan simulator] --> I
```

The SDK owns the JSON-RPC lifecycle, method dispatch and wire serialization. The outer ASGI middleware intercepts only the exact path. It invokes the SDK subapplication with its original path, avoiding prefix duplication and slash redirects. A dedicated CORS policy and SDK header checks apply there. Existing REST validation, error handlers, health and CORS run on other paths. Uvicorn uses one listener. There is no independent MCP daemon.

FastAPI enters the simulator context and a fresh server.session_manager.run() per lifespan. The manager drains before the worker stops. Creating a manager per startup also supports repeated test applications. A bounded AnyIO worker runs authentication, then another worker handles the complete synchronous tool transaction. The auth session closes before dispatch. Request state carries the verified UUID, correlation and engine. Tool handlers reload the active user, use an independent session and return serialized data. Services own commits and transaction rollback. Context exit releases connections and rolls back incomplete work including read transactions. No lock spans a conversation.

```mermaid
flowchart LR
  R[REST adapters] --> D[Discovery]
  R --> C[CartService]
  R --> K[Checkout]
  R --> O[OrderService]
  M[MCP tools] --> D
  M --> C
  M --> K
  M --> O
  D --> P[Shared data and policies]
  C --> P
  K --> P
  O --> P
  P --> DB[(17 tables)]
```

The registry maps each declared name to one category. Only registered names reach method lookup. The adapters never send a second HTTP request to perform commerce. Version d74e1f9027b1 remains current. No migration, index change or additional persistence layer was required.

## Compatibility decision

The competition brief, archive README and 40 supplied intent cases informed tool selection. Dish ID is sufficient to resolve a restaurant at add time. The fixtures describe scenarios, not special-case outputs. The external contract uses pre-issued credentials and the eight named tools.

Selected the stable [official Python SDK](https://github.com/modelcontextprotocol/python-sdk) mcp and mcp-types 2.4.0 after checking the release index, resolver and installed interfaces. The index also offered 1.30.0. Version 2.4.0 supplied both protocol eras without changes to existing pins. Used the v2 low-level Server constructor with on_list_tools and on_call_tool, explicit Pydantic schemas and CallToolResult. See [ASGI integration](https://py.sdk.modelcontextprotocol.io/run/asgi/), [client transports](https://py.sdk.modelcontextprotocol.io/client/transports/) and the [tools contract](https://modelcontextprotocol.io/specification/2025-11-25/server/tools). No v1 initialization decorators or separate framework.

The host ran Python 3.12.14, Docker ran 3.12.16. FastAPI 0.168.3, Starlette 1.11.2, Pydantic 2.14.4, HTTPX 0.29.0 and HTTPX2 2.18.1 passed dependency checks. The SDK client uses HTTPX2 auth. The audit uses HTTPX for REST. Dependencies are pinned in backend/requirements.txt.

| Revision | SDK registry and actual evidence |
|---|---|
| 2024-11-05 | Handshake registered. No compatibility claim for old transports. |
| 2025-03-26, 2025-06-18 | Handshake registered, untested with clients here. |
| 2025-11-25 | Inspector 2.20.0 and forced legacy Python Client. initialize, notifications/initialized, tools/list and tools/call tested across client and ASGI checks. |
| 2026-07-28 | Python Client auto discovery via server/discover and per-request protocol headers. Live tool suite and benchmark. |

The [Streamable HTTP specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) covers the tested legacy era. The SDK handles version-specific headers. Use application/json POST and accept both application/json and text/event-stream. Stateless HTTP with JSON replies needs no durable MCP session or standalone event stream. Authenticated GET, DELETE and PUT returned 405 in transport tests. Initialized notifications returned 202. Unsupported versions, content types and rejected origins fail before execution. An MCP result can report a business failure inside HTTP 200.

## Timing and recovery

The default speed remains 60×. The evaluator run used 5× to allow approximately 30 wall seconds to reach PREPARING with ten prep minutes. The equivalent windows at 60× and 1× are 2.5 and 150 seconds. Both clients cancelled in time at 5×. Choose 1× for longer human deliberation. Timings vary by order. Speed is an operator setting at placement. Existing absolute schedules survive a restart. Only PLACED and ACCEPTED are cancellable. During the restart audit a direct database read verified worker advancement before any tool could reconcile the order. A reconnect using the same token observed the advanced status and cancellation_closed.

See [live results](MCP_AUDIT_RESULTS.md), [trust boundaries](MCP_SECURITY.md) and [the technical walkthrough](MCP_WALKTHROUGH.md).
