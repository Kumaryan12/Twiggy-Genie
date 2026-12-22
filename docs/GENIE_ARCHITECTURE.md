# Genie architecture

## Execution and trust boundaries

```mermaid
flowchart TD
  U[Signed-in user] --> W[Next.js Genie page]
  W -->|JWT| A[FastAPI conversation API]
  A --> S[(Owner-scoped conversations, turns and approval rows)]
  A --> G[LangGraph turn]
  G -->|Bounded context and schemas| P[Groq]
  P -->|One proposed action| G
  G --> V[Tool and intent validation]
  W -->|Separate decision| D[Authenticated decision API]
  D --> S
  D --> E[Privileged dispatcher]
  V --> C[Official Python MCP client]
  E --> C
  C -->|Bearer Streamable HTTP| M[Existing /mcp endpoint]
  M --> B[Discovery, CartService, Checkout, OrderService]
  B --> DB[(Commerce tables)]
  B -->|Verify claimed temporary change| S
```

One agent orchestrates one request at a time per account. Conversation code accesses only identity and Genie tables. It uses a fresh Python SDK client per turn or decision, with HTTPX2 authorization on each request, no redirects and an operator-controlled target. Docker connects to its own API listener at `http://127.0.0.1:8000/mcp`. The ASGI event loop remains free while remote work runs. Synchronous persistence uses worker threads. No database transaction spans an await for inference or commerce.

## Execution graph

```mermaid
flowchart TD
  A[Authenticate, claim lease and store turn] --> B[Prepare and refresh cart]
  B -->|Explicit restriction| C[Persist through MCP]
  C -->|Valid| P[Plan with Groq]
  C -->|Repair needed| F[Grounded response]
  B -->|Natural language| P
  B -->|Explicit command| E[Validate and execute]
  B -->|Ambiguity or preference review| F
  P -->|Tool proposal| E
  P -->|Finish or clarify| F
  E -->|Need another step| P
  E -->|Result, preview or decision request| F
  E -->|Refusal or limit| F
  F --> H[Persist reply and release lease]
  H -->|Pending resource only| I[Wait outside the graph]
```

The StateGraph nodes are prepare, plan and execute. Conditional edges carry only a routing label. The request-local Agent object holds observations and counters. Private preview data goes directly to persistence when the graph ends. The model has no state-writing node. Explicit commands enter execution without a provider call. An unavailable model stops natural-language planning with a controlled error. Explicitly recognized constraints may already have been applied. Examine tool_trace and cart.

The [LangGraph graph API](https://docs.langchain.com/oss/python/langgraph/use-graph-api) controls routing. We chose application-owned transactions instead of serializing graph state. [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence) and [interrupt semantics](https://docs.langchain.com/oss/python/langgraph/interrupts) informed the decision. A subsequent authenticated decision starts a separate request. It never re-enters a node that previously performed a mutation.

## Durable state

```mermaid
erDiagram
  USERS ||--o{ GENIE_CONVERSATIONS : owns
  GENIE_CONVERSATIONS ||--o{ GENIE_TURNS : orders
  GENIE_CONVERSATIONS ||--o{ GENIE_APPROVALS : binds
  GENIE_CONVERSATIONS {
    uuid id PK
    uuid owner FK
    int version
    jsonb context
    uuid lease
    timestamp until
  }
  GENIE_TURNS {
    uuid id PK
    uuid conversation_id FK
    int sequence
    string client_message_id
    string message
    jsonb response
  }
  GENIE_APPROVALS {
    uuid id PK
    uuid owner FK
    uuid conversation_id FK
    string kind
    string status
    jsonb summary
    bytes protected
    uuid execution_key
    timestamp expires
    jsonb result
  }
```

Revision `f08c4a19de31` follows `d74e1f9027b1`. Each turn stores the user message and assistant reply as a pair. The sequence and client message ID are separately unique within a conversation. The conversation revision also advances on decisions, so gaps are normal. A composite foreign key binds approval owner and conversation. A partial unique index permits one pending approval per conversation. Check constraints cover allowed states, encrypted material and completed receipts. Each record has created and updated timestamps.

The account row serializes short lease claims. The default lease lasts 80 seconds, 20 seconds beyond the turn deadline. An outstanding lease blocks another account-local turn. A stale worker cannot overwrite a newer lease. A completed duplicate returns a historical reply without a decision. An interrupted duplicate never silently dispatches another mutation. Refresh the current cart and orders before continuing.

History includes the most recent eight completed turns, clipped to 400 characters per side, plus current cart and up to five choices or recent orders. The history setting uses a conservative UTF-8 byte budget for serialized context, excluding fixed instructions and schemas. Conversations accept new turns up to revision 500. There is no cross-conversation preference learning. Independent conversations still operate on the same account's active cart.

## Dependencies and operation

Pinned Python 3.12 stack includes Groq 1.7.0, LangGraph 1.3.5, langgraph-checkpoint 4.4.1, langgraph-prebuilt 1.2.0, langgraph-sdk 0.4.17, langchain-core 1.9.6, langsmith 0.18.1, cryptography 51.0.1, HTTPX 0.29.0, HTTPX2 2.18.1 and [MCP SDK](https://github.com/modelcontextprotocol/python-sdk) 2.4.0. See [all runtime pins](../backend/requirements.txt). There is no separate LangChain agent or PostgreSQL checkpoint package. LangSmith tracing is disabled around graph execution.

| Variable | Default and meaning |
|---|---|
| GROQ_API_KEY | Empty, inference unavailable. Keep server-side. |
| GROQ_MODEL | openai/gpt-oss-20b, provisional. |
| GROQ_FALLBACK_MODEL | Empty, reserved. No automatic failover or re-execution. |
| GENIE_MCP_URL | Exact local URL above or operator-trusted HTTPS /mcp URL without embedded credentials, query or fragment. |
| GENIE_MAX_MODEL_CALLS | 8, range 1–12. |
| GENIE_MAX_TOOL_CALLS | 12, range 2–24 including the opening cart check. |
| GENIE_MAX_TURN_SECONDS | 60, range 2–120. |
| GENIE_MAX_HISTORY_TOKENS | 12000, range 2048–24000, conservative byte bound described above. |
| GENIE_APPROVAL_KEY | Independent Fernet key for durable purchase approvals. See [key handling](GENIE_APPROVAL_PROTOCOL.md). |
| ORDER_SIMULATION_SPEED | Compose default 60. Use 1 for Genie evaluation. |

The recursion limit is twice the model-call cap plus six. Provider timeout is 18 seconds, SDK read timeout 12 seconds and individual tool timeout 10 seconds. Approval dispatch has its own turn deadline. Operator failures should be investigated with the redacted event ID and error code.
