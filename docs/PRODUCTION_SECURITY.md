# Production security review

| Boundary | Enforcement and remaining considerations |
|---|---|
| Identity | API verifies HS256, issuer, audience, expiry, active user and UUID subject. Production startup rejects a missing signing key or a short effective key. Keep keys independent from local development. |
| Browser | Same-origin allowlisted Next gateway uses a Secure, HttpOnly, SameSite=Strict cookie with a session fingerprint. State-changing requests require the configured Origin. Logout removes the cookie. JWT expiry remains the backend boundary. |
| External evaluation | The token endpoint retains the organizer JSON contract and public passwordless provisioning. MCP requires a bearer and evaluates its active subject per request. Own carts, confirmations, orders and streams remain isolated. |
| Network | MCP enables SDK Host and Origin validation with exact production hosts and HTTPS origins. No trailing slash redirect. Internal Genie calls use an explicit loopback origin and still authenticate. PostgreSQL has no public listener in the deployment design. |
| Proxy trust | Uvicorn ignores forwarded peer headers. Spoofed client headers do not select a new in-process rate bucket. An edge or shared frontend can aggregate users under the same peer. Verify edge limits and authenticated abuse monitoring before public inference. |
| Resource limits | Closed schemas, bounded request and event bodies, process-local rate and connection limits, bounded pool, and shared synchronous/background turn capacity. The API operates with one worker until cross-process capacity and cancellation invariants are verified. |
| Confirmations | No raw confirmation material in journals. Renewed previews and stable idempotency keys bind current state. Ordinary and high-value decisions remain separate. Persist the Fernet key across releases. |
| Prompt and cuisine | Catalogue descriptions stay outside model context. Rejected generated cuisine filters are retried once only with one supported term in the user message. Other filters stay in place. Explicit unavailable terms and ambiguous evidence require clarification. |
| Debug and testing | Production docs and OpenAPI routes are disabled. Slash commands are rejected at request validation. The ordinary checkout review uses shared MCP validation and the protected approval controller. No production HTTP API accepts clock overrides, model fixtures, simulator speed or provider credentials. |
| Operational logs | No access logs on Uvicorn. Structured app logs include action classes and internal correlation identifiers. Restrict access and retention. Do not upload raw captures or provider error bodies. |
| Hosted release | Enforce spend controls before enabling public inference. Validate real edge behavior, authentication failures, cookies, slow SSE clients and recovery on the authorized host. Local TLS rehearsal cannot establish hosted compliance or load capacity. |

## Publication audit

Phase 16B confirmed private repository visibility and re-ran the full candidate history scan. Hosted security checks require the actual Railway edge and isolated evaluation identities. [Remote CI](REMOTE_CI_RESULTS.md) · [Hosted MCP](HOSTED_MCP_VERIFICATION.md) · [Hosted streaming](HOSTED_STREAMING_VERIFICATION.md).

The GitHub repository is private, uses `main` and was created 2026-12-21 at 07:14:20 UTC. The earliest local commit is dated 2026-12-21. Phase 16A began 47 commits ahead and zero behind the saved `origin/main` tracking ref. No remote writes or rebases were used. Remote metadata showed two previous workflow runs with the latest completed successfully. The updated release workflow has no remote result yet.

History inspection found no tracked environment file or raw archive and the largest historical blob was 224,181 bytes, a package lock. The 13 historical screenshot blobs were also OCR-checked for bearer, JWT, Groq-key, database-URL and email markers. No such markers were flagged. This check cannot prove the absence of every private detail. Review screenshots and privacy release approvals before any public visibility change. The full Gitleaks scan initially flagged two generic key matches at `2438c51` in `backend/tests/security/test_properties.py`. Both refer to an existing cart item UUID assigned by a generated test. Exact fingerprints are recorded in `.gitleaksignore`. No credential value is used as an ignore pattern.

The official dataset README requests seeding the competition API and preserving original IDs. It does not grant redistribution rights for the raw archive. Keep it out of source and image layers. Confirm organizer permission before exposing catalogue data in a public deployment. The source archive is fetched from the organizer URL only for approved usage and verified against the saved checksum.
