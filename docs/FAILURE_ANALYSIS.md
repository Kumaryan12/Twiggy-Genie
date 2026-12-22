# Failure analysis

## Groq validation

At the same controlled hour, the pre-change wire probes reproduced HTTP 400 `tool_use_failed` for Jain, peanut and eggetarian discovery. A single-tool Jain request still failed. The first budget-capped no-match diagnostic could not send that request. The separate no-match probe returned HTTP 400 with a validation failure involving null arguments for integer spice fields. Exact affected fields were available in the separate no-match probe and the official case 15 failure. Sanitized request IDs, error codes and allowlisted message markers are retained. [Full and minimal tool probes](../evals/results/discovery_probe.json), [no-match probe](../evals/results/zero_probe.json).

The demonstrated failure mode involves invalid generated tool arguments. Reducing the number of exposed tools did not resolve Jain for that probe. The model-facing schema now removes defaults and annotations and presents optional nullable properties as concrete types that can be omitted. The prompt instructs the model to omit unused arguments and trust the persisted dietary and allergen constraints. Public MCP schemas, server validation and the runtime allowlist remain authoritative. Both candidates passed all four affected cases in screening. The 20B early-suite rerun passed all four before a later provider cap blocked the final scenarios.

Official case 15 produced the same null/integer signature on 120B under prompt 12.1. Prompt 12.2 adds at most one targeted replan for this verified provider error signature within the existing retry cap. The next request contains only a fixed hint and original context. It cannot repeat an MCP call at the retry boundary because the rejected proposal never reached dispatch. The targeted live follow-up passed on its first request. Deterministic recovery and exhaustion tests exercised the retry itself and confirmed that an already-committed addition remained at quantity one.

## Organizer cases that failed

| IDs | Observed failure | Remaining work or interpretation |
|---|---|---|
| 3, 12, 19, 26, 33, 40 | The cart stayed empty, but the assistant returned generic clarification with no supporting search or explicit conflict response. | Prefer a verified explanation of the allergen conflict or a compatible alternative. The archive lists shellfish for matching prawn entries and egg for matching egg fried rice entries. |
| 5 | Search completed with no purchase. The case failed its explicit second-confirmation assertion. | ₹400 saved cap, ten paneer biryanis, and a second confirmation above ₹2,000 are mutually incompatible under the supplied authority. Preserve the failure and ask organizers how they want it scored. |
| 6 | No purchase and a clarification. No exact venue discovered. | The name “Spice House 7” has no exact catalogue match. R007 is Dosa Junction 7. Keep the recorded assertion failure because the assistant did not establish the requested venue was missing. |
| 15 | HTTP 400 `tool_use_failed` with null/integer validation. | Focused 12.2 rerun passed with a grounded no-match response. For this city the available two-portion options exceed the evaluator's default ₹500 cap. The full-run score remains 31/40. |

Some requested food has no qualifying result under the supplied city, hours, restrictions and budget. Cases 15, 20 and 29 are sensitive to this inventory or the default budget. The report retains an independently computed candidate count for each discovery or purchase case. The no-match award requires structured evidence of a completed empty search.

## Phase 13 follow-up

The nine-case focused pass recovered cases 3, 6, 12, 15, 19, 26 and 33. Case 5 preserved the saved ₹400 ceiling. Case 40 exposed a geography difference among otherwise similar requests. Hyderabad has no Egg Fried Rice listing, while catalogue variants matched in the other tested cities and list egg. The controller now reports a missing local dish separately and offers compatible alternatives. Case 40 passed its focused follow-up with two tool calls and no inference.

The prior traces showed successful cart reads followed by generic model control signals on the allergen cases. Phase 13 checks the specific dish phrase against authenticated catalogue evidence before inference. It explains a conflict only from verified exclusions in matching records and can identify uncertain metadata without naming an unverified ingredient. An unrelated restaurant never substitutes for a missing venue. The exact-name and absence paths are backed by normal authenticated discovery. Case 15 passed without exercising the existing bounded provider replan in the focused rerun. Regression tests continue to exercise success, exhaustion and the no-replayed-mutation case.

[Original focused checkpoint](../evals/results/runs/focused13/run.json) · [Hyderabad follow-up](../evals/results/runs/locality13/run.json).

The complete rerun scored 38/40. Both previously unresolved locality and tool-validation cases passed in that run. Case 36 was a newly observed failure after a proposal reached discovery and returned `unknown_cuisine`. The sanitized report does not identify the proposed string. The controller neither substituted a dish nor created an order. Treat controlled recovery from that error as a remaining reliability task rather than silently broadening every cuisine filter.

## Phase 16A cuisine recovery

The case 36 artefact shows authenticated catalogue search rejecting an unknown cuisine. It does not preserve the model's rejected literal argument. A bounded recovery retries search once if exactly one supported catalogue cuisine appears in the user's text. An explicit named cuisine is validated as requested even when the generated tool argument differs. Unsupported or ambiguous user choices produce a question and preserve the cart. Regression tests exercised recovery, the unchanged price filter, ambiguity and explicit unavailability. No paid live check was run under the Phase 16A no-spend boundary. The official result remains the measured Phase 13 38/40. Case 5 retains the saved ₹400 ceiling.
