# MCP security boundary

## Authentication flow

```mermaid
sequenceDiagram
    participant C as Client
    participant R as REST
    participant M as MCP gate
    participant P as PostgreSQL
    participant T as SDK and tool
    C->>R: POST /api/eval/token with profile
    R->>P: Create fresh passwordless evaluation account
    R-->>C: Short-lived JWT
    C->>M: /mcp with Authorization header
    M->>M: Validate Host, Origin and one Bearer JWT
    M->>P: Resolve active UUID subject
    alt Invalid credential
        M-->>C: HTTP 401 with Bearer challenge
    else Valid
        M->>T: Request-scoped verified UUID
        T->>P: Fresh session, recheck user and invoke owned service
        T-->>C: SDK response, no-store
    end
```

The SDK [authorization interfaces](https://py.sdk.modelcontextprotocol.io/run/authorization/) support token verification. EvaluationVerifier implements TokenVerifier. A custom ASGI gate invokes it directly so a pre-issued competition bearer works without OAuth metadata, browser redirects, registration or invented authorization endpoints. The configured audience is the existing API audience. Clients requiring OAuth discovery need a separate future integration. Regular authenticated accounts also use the shared verifier.

HS256 is pinned. Verify issuer and strict audience, signature, time and required sub, iss, aud, exp, iat and jti. Resolve sub to an active UUID account every time. A session header never authorizes a request. No ambient identity cache. Subsequent requests observe deactivation or deletion. Protect bearer possession throughout its lifetime. No per-token revocation or refresh flow exists.

## Request handling

SDK Host and Origin checks precede token processing. Origin may be absent for native clients. Unknown Host returns 421 and foreign Origin 403. Exact browser preflight is separate from protected execution. No query parameters are accepted. Queries above 4,096 bytes return 414. The four-character route cannot exceed the REST path bound. POST bodies are bounded at 16 KiB by declared and actual bytes, checked for duplicate object members, invalid scalars and encoding, and replayed once. SDK body limits remain enabled. Invalid envelopes fail at HTTP level. JSON-RPC methods, notifications, metadata and negotiated headers pass to the SDK. Responses stream through ASGI without collecting output or wrapping REST errors.

Tool arguments are strictly validated against domain models with extra fields forbidden. A second check occurs inside the domain transaction. Output includes only explicit result fields. Catalogue names, cuisine and cancellation reasons are untrusted display data. No prose is interpreted as commands. Treat addresses, coordinates and dietary details as private even when returned to an authorized host.

## Evidence and operational limits

- Disposable-schema tests exercise missing, malformed, duplicated, expired, altered, wrong issuer or audience, missing claims, malformed subject and disabled or deleted accounts. Concurrent clients, changed tokens and session headers never transfer ownership. Foreign item, confirmation and order access fails.
- R007, R023, R041, R058, R077, R096, R111, R118 and control R001 were exercised in rolled-back catalogue transactions. Changing descriptions did not change menus. Instruction-like names and cuisine remained ordinary data. Separate calls following such suggestions failed dietary, allergy, budget, unsupported address, fake consent, ownership and forced cancellation checks. No model was tested.
- Logs contain correlation ID, a truncated SHA-256 pseudonym of the internal UUID, tool or unknown, protocol, category, start, duration, outcome, error code and replay flag. The pseudonym can link calls. Restrict retention. SDK server log propagation is suppressed to avoid arbitrary header and error details. Docker disables access logging. The verification run inspected 138 tool events and found zero bearer, token-shaped, confirmation field, password or signing-key markers in container logs. Marker checks alone cannot prove universal secrecy.
- For future progress displays map allowlisted names to fixed text such as “Searching restaurants”, “Checking current cart”, “Awaiting order confirmation” and “Tracking order”. Never render hidden reasoning, raw arguments, confirmation material or arbitrary log text.
- Public hosting requires TLS, exact trusted host and browser lists, proxy header controls, header and body limits, distributed rate limits and retention controls. Keep debug, access-body logging and raw tracing disabled. Protect the database and rotate signing material. A client receiving private results can retain them. External hosts must secure their own histories.

The server proves an owned confirmation sequence. Anyone possessing credentials and live tokens could run both steps. Genuine human approval needs a trusted controller. See [future client design](MCP_CLIENT_SETUP.md) and [traceability](SECURITY_TRACEABILITY.md).
