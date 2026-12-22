# Phase 11 · Streaming architecture

A message POST creates work. Two read-only feeds observe the turn journal and existing delivery history. The [wire reference](SSE_EVENT_REFERENCE.md) covers recovery. No browser connection owns a worker or a purchase.

```mermaid
sequenceDiagram
  participant B as Browser
  participant N as Next gateway
  participant A as FastAPI
  participant P as PostgreSQL
  participant G as LangGraph
  participant M as Authenticated MCP
  B->>N: POST turns with stable client message ID
  N->>A: Verified session bearer
  A->>P: Lock owner, deduplicate, reserve and insert turn
  A-->>N: 202 turn ID
  N-->>B: Turn ID
  par Independent worker
    A->>G: Prepare, plan, execute
    G->>P: Commit tool.started
    G->>M: Validated complete call
    M-->>G: Actual result
    G->>P: Append sanitized outcome
    G->>P: Commit reply, optional protected review and terminal event
  and Reconnectable observer
    B->>N: GET events after sequence
    N->>A: GET with bearer
    A->>P: Read committed events
    A-->>N: SSE frames
    N-->>B: Incremental response body
  end
  B->>N: Refresh conversation and basket
  opt Separate user gesture
    B->>N: POST decision for current review
    N->>A: Existing authenticated controller
    A->>M: Dispatch claimed operation
    A-->>B: Receipt, challenge or recovery state
  end
```

## Execution

FastAPI and Starlette use an async generator with StreamingResponse. Existing request limits and MCP protocol boundaries remain in place. The existing synchronous /messages and new asynchronous /turns call the same Agent. The synchronous path returns the original body for the evaluation driver. The asynchronous path keeps a strong task reference until completion and admits up to eight active or claiming asynchronous jobs per process. Existing keys can be resolved even at capacity. Shutdown cancels and joins the task set. No restart queue replays a partially executed graph.

The active owner lock and existing conversation lease fence writers. The initial transaction commits the message, sequence and first journal row together. Every event append verifies the lease in a new worker-thread transaction. The final commit saves the reply, releases the lease and includes any approval record and completion signal. Alembic revision a86b12cd70ef adds a checked JSONB array to genie_turns. Existing turns get an empty journal. A short bounded array trades write amplification for a single ownership and deletion lifecycle. The unique turn key and owner lock serialize the entire append. There is no cross-turn ordering guarantee.

The current prepare, plan and execute nodes emit at the model and MCP dispatch boundaries. The server retains control of stage names and payload shapes. All proposals are received as whole SDK responses. No token or argument fragments are executed, rendered or logged. This choice preserves complete JSON and schema validation and controller-generated status. Real progress precedes a final validated reply fetched from detail. Model processing and execution traces are distinct. No artificial typing delays, percentages, Graph debug streams or raw state dumps are used.

## Tracking and reconnection

The browser starts from an owned order detail and subscribes after its last event sequence. A first committed query and every subsequent short read include all existing history for that order. A commit between queries therefore appears on the next read. A stream never advances the state machine. The existing worker and authorized order service do that. Delivery events carry both effective and recorded time. On progress the browser refreshes the original receipt and current timeline, then stops on terminal state. Network failure activates authenticated status reads between bounded reconnect attempts. There is no parallel constant polling while connected.

Fetch with a streaming decoder carries the required session headers. Each attempt aborts on navigation or cleanup. A terminated connection resumes with its last applied sequence. A full reload checks the selected conversation against the active owner list and replays a running turn from zero. Completed conversations use stored messages and current pending state. Temporary turn traces are keyed by event ID. Historical amounts and summaries never overwrite the current basket. The Next handler passes the upstream ReadableStream through directly.

## Compatibility and deployment

Verified installed FastAPI 0.168.3, Starlette 1.11.2, LangGraph 1.3.5, Groq 1.7.0, MCP 2.4.0 and Next.js 16.5.3. No package changes. References consulted include [FastAPI streaming](https://fastapi.tiangolo.com/advanced/custom-response/), [Starlette responses](https://starlette.dev/responses/), [LangGraph streaming modes](https://docs.langchain.com/oss/python/langgraph/streaming), [Groq generation](https://console.groq.com/docs/text-chat), [local tool calls](https://console.groq.com/docs/tool-use/local-tool-calling), [rate limits](https://console.groq.com/docs/rate-limits), [MDN SSE](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events) and [Next route handlers](https://nextjs.org/docs/app/api-reference/file-conventions/route).

Preserve the exact application origin, HTTPS, session headers and forwarding of Last-Event-ID. Disable proxy buffering, response transformation, compression buffering and caching for event routes. Allow the heartbeat through and configure upstream timeouts beyond the 45-second connection window. Validate first-frame arrival again on any new infrastructure. Short database reads are deliberately simple and cost queries per observer. For larger deployments measure PostgreSQL load, coordinate capacity across replicas and consider notifications as wake-ups while retaining the durable cursor.
