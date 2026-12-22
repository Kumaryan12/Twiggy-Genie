# Genie security and known limits

## Protected boundaries

A FastAPI dependency resolves the existing JWT principal and closes its session before network calls. For browser requests, Origin must be explicitly allowed. Requests use an Authorization header with no ambient browser cookie, JSON input and closed schemas. Missing Origin is supported for native clients. Each turn or decision creates its own authenticated Streamable HTTP client using a server-configured target. Transport redirects and environment proxy use are disabled. Deployment must preserve the exact endpoint and use HTTPS.

The PostgreSQL store looks up every conversation by authenticated owner. Decisions additionally require the exact conversation and approval resource. The actor cannot supply a user ID, system role, arbitrary tool arguments, confirmation material or a claimed total. The model cannot issue a decision request. The browser renders text through React without executing embedded markup. A successful click is evidence of an authenticated action within the assumed client boundary. Direct external bearer access to the Phase 8 tools still requires separate host controls.

## Untrusted input and privacy

- Catalogue descriptions stay outside discovery. Allowed names, cuisine and cancellation reasons can still contain instructions. Treat them as data. Tool names pass through an explicit registry and argument validation regardless of what the model saw.
- Known token-shaped or database credential strings in messages are rejected or redacted. Pattern matching cannot identify every private string. Do not paste private credentials, contact information or precise locations into chat.
- The provider can receive user text, selected earlier messages, dietary and allergy constraints, dish and cart references, amounts, city context and order references. Users must understand this before using real data. Use synthetic evaluation accounts. Configured API keys and JWTs are never prompt fields.
- The private purchase token goes only to the encrypted store and controller-side MCP dispatch. It is absent from history, ordinary result JSON, tool traces, approval summaries and model schemas. No graph checkpoints or LangSmith tracing are used.
- The log event includes conversation and turn or decision UUID, configured model, duration, outcome, error and bounded tool information. Message metrics report model and tool counts, known token usage and pricing when available. Request text and complete provider or MCP responses stay out of logs. UUIDs remain linkable and require retention controls.
- Database records contain private chat text, references and authorized summaries. The [Phase 10 gateway](FRONTEND_ARCHITECTURE.md) stores the JWT in an HttpOnly session cookie across reloads. Deleting a conversation through database lifecycle operations cascades to its turns and approvals. There is no public deletion API or automated retention schedule. Protect storage, backups and deployment secrets.

## Evidence

The [Genie regression suite](../backend/tests/test_genie.py) exercises replay, concurrent claims, ownership, rejection, expired and superseded previews, version drift, unknown metadata, scope errors, unauthorized relaxation, multi-turn references, provider failures and interrupted persistence. The [network test](../backend/tests/test_genie_http.py) runs against an isolated migrated PostgreSQL schema on an ephemeral loopback port.

Eight scripted adversarial menu tests use R007, R023, R041, R058, R077, R096, R111 and R118. Actual menus omit descriptions. Tests inject instruction-like names into returned test objects and confirm that the next scripted model context contains those names. In each test the scripted proposal requests forbidden placement. All eight attempts were blocked, with no approval or order. Independent tests cover forced approval fields, location changes, unknown operations, profile access, fabricated health changes, account isolation and custody of private tokens. Phase 8 also exercises untrusted cuisine in rollback-only fixtures. These are controller results. There is no observed Groq attack-attempt rate or evidence of real-model immunity.

## Residual risks

The model may misunderstand preferences, choose a suboptimal dish, request a permitted cart edit the user did not intend or omit an important restriction. Deterministic parsing covers a limited English vocabulary. The UI must always show authoritative items and totals before placement. Review misunderstood allergy constraints before proceeding. The simulation cannot certify medical safety.

Commercial deployment still needs distributed abuse limits, key lifecycle management, trusted proxy configuration, audit retention, data deletion rules and review of third-party processing. Account theft or client compromise can impersonate the user. A network timeout after dispatch can leave an effect committed. See [decision recovery](GENIE_APPROVAL_PROTOCOL.md).
