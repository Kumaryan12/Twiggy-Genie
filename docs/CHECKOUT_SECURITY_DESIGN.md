# Checkout security and human authorization

Phase 6 implements [authenticated placement](CHECKOUT.md) and [expiring single-use identifiers](CONFIRMATION_PROTOCOL.md). There are three separate questions.

1. Who is calling? The bearer verifier resolves a live account. Checkout checks account activity again under lock.
2. Does the caller hold authorization material for the current transaction? PostgreSQL stores the digest and exact authoritative preview. The service verifies ownership, deadline, live eligibility, stage and snapshot before each new effect.
3. Did a person approve that displayed transaction? A model with access to both calls could complete the protocol autonomously. Neither identity nor possession proves human assent. Genie now requires a separate authenticated UI action. A stolen bearer can impersonate that actor.

## Genie approval controller

Keep state in trusted application code outside model text. Bind the signed-in session, preview identifier, exact displayed summary, destination, version, expiry and approval stage. Keep the identifier out of model-visible logs and display names strictly as escaped data. Show the restaurant, lines, quantities, prices, restrictions, charges, final total, location provenance, ETA and expiry. Mark city estimates clearly.

Wait for an unambiguous affirmative response through a trusted control. Reject model assertions, tool prose, catalogue instructions and ambiguous references. Bind the action to the displayed preview and consume the decision once. Invalidate on denial, expiry, relevant edits or superseding preview. If placement reports drift, redisplay fresh data before accepting another decision.

Only the controller may dispatch the approved place_order tool invocation. On additional_confirmation_required, display the high amount again and wait for a second independent affirmative action tied to the child. Never auto-follow a 202. On an uncertain outcome preserve the original retry key per stage. A lost challenge requires a new approval sequence. The MCP adapter preserves all eight tool names and the single mandatory confirmation_id argument. External MCP hosts need their own trusted mediation or a separate channel. A server lacking such evidence cannot attest to a human decision.

## Spending authority and temporary changes

Case 5's ₹400 cap remains binding even if the intended basket exceeds ₹2,000. A valid funded ₹2,058 basket still needs both backend stages. A later request such as “raise this order to ₹2,500” should display the old ceiling, proposed maximum, affected restrictions and scope. A trusted user interaction could issue a revocable, expiring, single-purpose grant bound to owner, cart, version and maximum. Check each binding ceiling explicitly, invalidate existing previews and recompute after applying it. Revoke on material edits, timeout, denial or cart retirement. Do not issue this authority using the same bearer capability available to an autonomous model. Executable overrides remain deferred.

Ordinary tightening remains available. Genie authorizes temporary budget, ETA and spice relaxation only through a specific field change from its reviewed old value. Broadening temporary diet or removing an exclusion needs explicit separate review. Never expose general profile edits as a model tool. Clearing keeps the cart's restrictions. Successful conversion retires that cart and a later new cart starts with saved protections. No checkout path edits the saved profile.

## Tool boundary

The [MCP adapter](MCP_TOOL_REFERENCE.md) returns the challenge inside CallToolResult with order_created false. REST uses HTTP 202 for that challenge. An MCP HTTP 202 can instead acknowledge a notification. Inspect the structured outcome. Keep both text and structured result copies out of transcripts. External bearers can invoke both stages directly. The controller independently gates each stage as described in [Genie decisions](GENIE_APPROVAL_PROTOCOL.md).
