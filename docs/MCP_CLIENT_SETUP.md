# MCP clients and ordering

Use the [evaluator quick start](../README.md#mcp-server--evaluator-quick-start) from the repository root. The local target is exactly `http://127.0.0.1:8000/mcp`. Configure a trusted HTTPS base for future hosting. The audit deliberately stays local. Use the pinned virtual environment and the seeded development DB. The Python process needs the local DATABASE_URL for independent count checks. Never send DB credentials to MCP.

## Official Inspector

The [Inspector documentation](https://modelcontextprotocol.io/docs/tools/inspector) and [official package source](https://github.com/modelcontextprotocol/inspector) describe the external client. The tested path is CLI 2.20.0. Node 26.0.0 raised an engine compatibility warning. Node 26.12.1 ran the checks. With the pinned CLI installed as in README, inspect available options with `mcp-inspector --cli --help`. If using the older Node locally, these commands install an isolated runtime and launcher in a fresh temporary directory.

```sh
TOOLS_DIR="$(mktemp -d)"
npm install --prefix "$TOOLS_DIR" --no-audit --no-fund node@26.12.1 @modelcontextprotocol/inspector@2.20.0
export PATH="$TOOLS_DIR/node_modules/.bin:$PATH"
node --version
mcp-inspector --cli --version
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_mcp_audit --smoke --inspector
```

The runner invokes the official launcher in CLI mode with the exact URL, `--transport http`, `--header`, `--method tools/list` or `--method tools/call`, `--tool-name` and typed `--tool-arg` pairs. A Node bootstrap reads the argument vector from stdin to keep sensitive arguments out of OS listings. It observes the outgoing protocol date via fetch without altering traffic. Only that date and verified aggregate results survive. Never enable shell tracing, redirect raw client output or put bearer values in npm arguments. Inspector independently negotiates and authenticates on each invocation. It validates menus, cart, receipt, tracking and a second order's cancellation. The recorded CLI run is the external evidence. GUI, Claude and Cursor compatibility was not tested.

For manual exploration launch `mcp-inspector` and use its private local URL. Choose Streamable HTTP and the exact target above. Add the Authorization header with the fresh bearer, connect and list tools. Use the quick start sequence, keeping client history private. If the UI uses a different origin, explicitly configure that trusted origin and restart the API. Do not turn off rebinding protection.

## Python client and reproduction

From the existing seeded workspace, run the following for the full recorded workflow. This interrupts the API once, replaces both aggregate reports and creates 24 simulated purchases including benchmarks. Python smoke alone creates two purchases. Inspector adds two more. Each run provisions fresh users and carts. Orders are retained.

```sh
ORDER_SIMULATION_SPEED=5 docker compose up -d --build api
# Once startup completes
curl -fsS http://127.0.0.1:8000/api/v1/health
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_mcp_audit --inspector --restart
```

Use R001 operating hours and an unchanged seed. The audit tests D0001, D0002, D0003, D0005 and D0301. At other times, use ordinary discovery to find available menus. Do not change operating hours or cutoff rules. The run fails closed if preconditions differ. With `--smoke` reports and benchmarks are skipped. Without `--inspector` no external client evidence is generated. Without `--restart` the live worker recovery and late cancellation checks are omitted. See [recorded measurements](MCP_AUDIT_RESULTS.md) and [machine-readable output](../evals/results/mcp_audit.json).

## Future Genie host

Use mcp 2.4.0 Client with a URL and a per-identity HTTPX2 auth object. The following minimal read-only integration uses the tested Bearer helper. For a future runtime isolate that small Auth implementation from the audit imports. Pass an internally configured base and raw JWT obtained through trusted application authentication.

```python
from mcp import Client
from scripts.run_mcp_audit import Bearer

async def read_cart(base, jwt):
    async with Client(base.rstrip("/") + "/mcp", auth=Bearer("Bearer " + jwt)) as client:
        tools = await client.list_tools()
        if "view_cart" not in {tool.name for tool in tools.tools}:
            raise RuntimeError("Cart unavailable")
        result = await client.call_tool("view_cart", {})
        if result.is_error:
            return {"error": result.structured_content["error"]["code"]}
        return result.structured_content
```

1. Scope clients, caches, idempotency keys and pending decisions to the verified account and conversation. Close on sign-out or token change. Use auto negotiation, or mode="legacy" for a handshake peer. Do not reuse identity through MCP session IDs. Treat credentials as server-side secrets.
2. Intersect discovered schemas with a fixed local allowlist. Treat all returned strings as data and reduce structuredContent to fields necessary for the current turn. Never append the serialized text fallback alongside it. Never send full confirmations, addresses, credentials or private history to a model.
3. Capture user-declared constraints outside untrusted catalogue text. Persist order restrictions before adding. Require an explicit user choice for location changes. Render live cart totals and repair failures. Retain a unique key per logical mutation and expected_version where supported.
4. Route preview and placement through trusted code. Keep the raw preview in private short-lived state, bound to owner, cart, version, amount, expiry and stage. Show the actual itemized snapshot and delivery destination. The model can propose an action. Only a genuine user decision should release the matching call. Reject stale, reused, denied or mismatched actions.
5. On a challenge replace the private token, preserve expiry, show the high total again and wait for an independent affirmative action. Use a fresh placement key for this stage. Never loop automatically. On ambiguous delivery retry only a known identical keyed operation when authorized. Otherwise reconcile through view_cart, list_orders and track_order. Lost challenges require a fresh preview and approval sequence.
6. Render approved progress labels and safe error guidance. Handle 401 by reauthenticating, protocol errors by correcting the call and cancellation_closed by tracking. Treat a returned PLACED receipt as immutable history. No decision controller or model executes in Phase 8.

### Ordinary order

```mermaid
sequenceDiagram
    participant U as User
    participant H as Trusted host
    participant M as MCP
    participant D as PostgreSQL
    H->>M: preview_order with current version
    M->>D: Revalidate and issue confirmation digest
    M-->>H: Summary and private token
    H->>U: Show items, delivery and total
    U-->>H: Explicit decision
    H->>M: place_order with token and retry key
    M->>D: Lock, recheck, consume and place atomically
    M-->>H: PLACED receipt
    H->>M: track_order by UUID
    M-->>H: Reconciled timeline
```

### Above ₹2,000

```mermaid
sequenceDiagram
    participant U as User
    participant H as Trusted host
    participant M as MCP
    H->>M: preview_order
    M-->>H: High total and private parent
    H->>U: Present exact purchase
    U-->>H: Decision one
    H->>M: place_order with parent and key A
    M-->>H: Child with original expiry, no order
    H->>U: Present amount and second decision
    U-->>H: Independent decision two
    H->>M: place_order with child and key B
    M-->>H: PLACED after revalidation
```

These host decisions describe required future behavior. The automated clients exercise only the server sequence.

## Phase 16A release candidate

Use the deployed backend's exact HTTPS `/mcp` URI after authorization. The developer page derives this from the frontend's configured public API origin. The endpoint requires the organizer's bearer and retains its exact Host and Origin checks. Before publishing, use the verified smoke runner on your own URLs with fresh isolated evaluation identities. [Runbook](DEPLOYMENT_RUNBOOK.md) · [Local TLS evidence](PRODUCTION_REHEARSAL.md).
