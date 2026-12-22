# Phase 10 browser architecture

## Route inventory

| Route | Ownership and behavior |
|---|---|
| / | Public landing, original bowl illustration, assistant and MCP links, direct API health probe |
| /developers | Public guide for evaluation provisioning and Inspector. Examples use placeholders. |
| /signup, /login | Regular account creation, sign-in and separately labelled passwordless evaluation |
| /genie | Owned conversations, model-backed recommendations, tool outcomes and pending reviews |
| /explore | Authenticated search, filters and pagination |
| /restaurants/[id] | Current venue availability and compatible menu |
| /settings | Profile review and explicit save confirmation |
| /orders, /orders/[id] | History, original receipt, live simulation and eligible cancellation |

The Next.js App Router uses dedicated landing, developers and Genie pages plus a constrained catch-all page sharing Workspace. The catch-all renders an unavailable screen for unknown paths. FastAPI decides resource ownership. On navigation a fresh shell requests the active subject before loading private data. Browser history restoration from the back-forward cache triggers reload.

## Session and API boundary

The browser calls the same-origin [route handler](../apps/web/app/api/%5B...path%5D/route.ts). Its method and path allowlist excludes raw preview, placement, generic proxying and MCP. The server forwards allowed requests to TWIGGY_API_URL (default http://127.0.0.1:8000). NEXT_PUBLIC_API_URL controls the public health probe and MCP guide. Set TWIGGY_WEB_ORIGIN to the exact canonical browser origin behind a proxy. Keep secrets in the backend environment. Use HTTPS outside loopback, restrict trusted hosts at ingress and disable request-body and credential logging.

The server consumes the JWT from the regular or evaluation response and returns a signed_in flag. A host-only HttpOnly, SameSite Strict session cookie uses Secure on HTTPS. The browser sends a custom header on every call. Mutations require the exact Origin. Cross-site Fetch Metadata is rejected. The /auth/me response adds a non-authorizing session fingerprint. Subsequent requests must match it, so an old tab cannot accidentally mutate another newly signed-in account. Only the server attaches the bearer. Responses use private no-store caching. Bodies are streamed into a 16 KiB bound. Neither client follows redirects. Security headers block framing, third-party form submissions and referrer disclosure.

Logout deletes the session cookie. The original JWT remains valid until expiry. A 401 hides private data and returns to sign-in. A compromised same-origin application or stolen bearer can still impersonate a user. Review cache behavior and log redaction again before deployment.

## Data flow

- [Workspace](../apps/web/app/workspace.tsx) owns the loaded profile, basket, conversation selection, pending decision and submission lock. Local React state suffices. Only the selected conversation UUID goes into sessionStorage. It must occur in the current subject’s server list to be restored. A new chat is created on demand. The latest 20 message pairs and 50 conversations bound display size.
- [ChatView](../apps/web/app/chat.tsx) uses React text nodes and structured fields. No HTML, Markdown or generated links execute. Recommendations are historical. Manual Add revalidates a dish with REST. The provider can neither navigate nor submit a decision. An interrupted message can be explicitly retried with its original ID in the current page. Reload fetches history without resending.
- [Catalogue](../apps/web/app/catalogue.tsx) requests nine results at a time, debounces text by 250 ms and ignores superseded reads. Search joins no client-side safety data. Opening a menu uses its own browsing filters. Saved and temporary exclusions remain server-enforced. Reset only resets the browsing form.
- [Basket and Review](../apps/web/app/ui.tsx) take server snapshots. Item writes carry expected_version and a per-action UUID idempotency header. Removal passes the revision in the query. The browser issues no automatic mutation retries. On failure it reads the cart again. Foregrounding refreshes the basket. A restaurant conflict leaves the previous basket intact. Clearing requires confirmation and retains temporary rules.
- Manual review sends the deterministic preview command through the same conversation endpoint as Genie. The API uses MCP and returns a safe resource. A dialog is bound to the pending ID. Expiry and version drift disable approval. Above ₹2,000 the challenge replaces that ID. A second user action is required. Decisions are reconciled through conversation detail and the same resource on an uncertain execution. The success link uses the receipt UUID. Purchase detail comes from the immutable order. See the [protocol](GENIE_APPROVAL_PROTOCOL.md).
- [Orders](../apps/web/app/orders.tsx) requests the owned detail every 10 seconds while active, skips hidden-page reads, stops at a terminal status or after 120 cycles and supports manual refresh. Cancellation requires another dialog and a current backend eligibility check. A failed cancellation refreshes the timeline. No refund is implied.
- [Settings](../apps/web/app/account.tsx) edits only supported profile fields. Changes may invalidate an existing review. Genie cannot call this REST adapter. Temporary cap increases use the existing preference resource. The ₹400 saved profile cannot spend above ₹2,000. Use an independently funded account for that test.

## Phase 11 update

The original order polling description above is superseded by [live tracking](STREAMING_ARCHITECTURE.md). Genie submits turns, reads progress through same-origin fetch with session headers, then reloads authoritative detail. Session storage also remembers the manual review route for a page reload. Browser logout signals other tabs to unmount observers. No credentials or private decisions are broadcast.

## Phase 13 controls

Settings manages purchase personalization through a closed authenticated gateway route. Genie offers explicit recommendation and reorder buttons. Explore has a Recommended for you sort with a regular ranking fallback. Both views use the same escaped food card and grounded reason text. [Inspection evidence](PERSONALIZATION_EVALUATION.md).
