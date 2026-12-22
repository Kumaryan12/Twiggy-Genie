# Genie prompt and action selection

The [system instruction](../backend/app/genie/model.py) requests one function proposal or a short control signal. [Groq local tool calling](https://console.groq.com/docs/tool-use/local-tool-calling) supplies function definitions. Temperature is zero, parallel calls are disabled, the completion limit is 1,024 tokens and automatic SDK retries are disabled. The request contains compact structured context and a record of already completed actions. Never send private confirmation material, credentials, full order snapshots or coordinates from the application.

## Tools

- Discovery and reads use search_restaurants, get_menu, get_dish, view_cart, list_orders and track_order.
- Cart proposals use add_to_cart, update_cart_item, remove_cart_item, swap_cart_item and update_cart_constraints.
- preview_order prepares a review. clear_cart and cancel_order prepare decision resources. These three proposals stop the turn.
- place_order is available exclusively to the trusted decision controller in Genie. Approval resources, administrative functions, generic HTTP, SQL, unrestricted account changes and simulator controls have no model interface.

The official client discovers all 15 MCP definitions. It requires the exact set and validates JSON Schema. The 14 model definitions retain required properties, types, units, bounds and closed objects. The controller hides expected_version and idempotency_key and disallows model-supplied latitude and longitude. Execution validates against the original schema, checks the independent runtime allowlist and derives version and retry identifiers internally. Model-generated constraint patches must exactly match the controller's interpretation. The already applied patch is never replayed by the model.

## How a turn works

A fresh view_cart provides restrictions and line IDs. Up to eight earlier user and assistant pairs and the last five relevant references help resolve “the first one” and “the cheaper one”. Search returns ranked eligible options from a single matching dish per venue. The current page determines available references. get_menu reads a venue when needed. The shortlist includes real dish ID, name, restaurant, price, rating and approximate ETA. It does not promise allergy safety.

Ordinary language includes soft preferences and hard limits. A cheap preference can request price ranking. Spicy can narrow discovery. Numeric spice bounds, explicitly stated diet, recognized exclusions, whole-INR caps and ETA limits pass through a separate deterministic evidence check. These changes are committed through MCP before another mutation. They can remain effective if later planning fails. If tightening makes a line invalid, report the affected items and offer repair. No automatic item deletion occurs.

The vocabulary is intentionally conservative. Unrecognized allergy language can require clarification. The parser cannot understand every paraphrase, negation or compound. Verify applied restrictions in the cart and review the exact purchase summary. A recognized request to increase a temporary cap starts a separate review. A claimed approval inside the request has no authority.

| Example | Behavior |
|---|---|
| “Order something” | Ask for a dish or cuisine. |
| “Make it two” | Require one clear item and an absolute update. Ask which item when ambiguous. |
| “Add two more” | Increment the selected line. The policy rejects treating that request as an absolute update. |
| “Replace D0001 with D0005” | Use atomic whole-line swap. Invalid replacements preserve the original. |
| “Replace one” on a multi-unit line | Explain the whole-line limitation and request confirmation of the intended quantity. |
| “Track my last order” | Resolve an owned reference, optionally via list_orders, then request current tracking. |
| “Cancel my last order” | Check current eligibility, present the reference and wait for explicit approval. |

## Grounding and failure behavior

The model can request WHICH_ITEM, WHICH_ORDER, WHICH_FOOD, WHICH_LIMIT or DONE. Unstructured assistant prose is discarded. The controller renders answers from returned data or a fixed clarification. It never renders model assertions of success. The policy refuses unsupported names and fields, injected authority, repeated calls and ungrounded quantities. Ordinary intent checks are heuristics. The deterministic commerce backend remains authoritative.

On version conflict refresh the cart, then ask for a new instruction. A restaurant conflict never discards the active basket. Budget and dietary failures suggest alternatives. Missing or expired confirmation requires new review. Repeated mutation proposals and loop ceilings stop further work. A partial turn reports completed steps. If transport delivery is uncertain, refresh before another mutation.

See [initial results](GENIE_EARLY_EVALUATION.md) and [Phase 10 live results](FRONTEND_TESTING.md).

## Phase 12 provider projection

Prompt 12.2 and omit-unset-v1 remove optional null representations and default metadata for Groq. The original MCP schema still validates dispatch. A rejected null/integer proposal can be replanned once with a fixed hint and the original context. [Failure analysis](FAILURE_ANALYSIS.md).

## Phase 13 grounded intent routes

The trusted controller resolves explicit reorder, familiar-food, named venue and narrowly matched allergen evidence requests through authenticated MCP. Private routing fields are excluded from Groq's schema. Generic or mixed evidence continues through the ordinary clarification path. Prior purchase descriptions and recommendation reasons are excluded from new model reference context. [Preference architecture](PREFERENCE_ARCHITECTURE.md).
