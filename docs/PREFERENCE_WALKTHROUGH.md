# Preference intelligence walkthrough

1. **Where do preferences come from?** Consented aggregation uses the newest 100 owned DELIVERED receipts and their immutable lines.
2. **Why exclude accepted and cancelled purchases?** Fulfilment represents a completed simulated transaction. Cancellation has no reliable meaning as a taste signal.
3. **Can retry receipts inflate preference counts?** No. The same placement returns the same persisted receipt. The aggregation groups lines by receipt ID.
4. **What is historically accurate?** Price, spice, quantity, order total and identifiers come from saved snapshots. Cuisine is the current catalogue label associated with the historical restaurant.
5. **What does opting out do?** Future ranking returns to ordinary discovery and the summary becomes empty. Earlier order records remain available.
6. **What happens at cold start?** With fewer than two delivered meals, eligible candidates use existing catalogue ranking and no history explanation is displayed.
7. **Why a deterministic ranker?** Stable scores and explicit evidence are easy to audit with sparse fixture histories and a small catalogue.
8. **How does a new restriction override a favourite?** The shared discovery service filters health, budget and availability before using historical scores. The browser test demonstrated a ₹300 cap excluding the prior ₹343 favourite.
9. **Can current restaurant menus be steered by the learner?** Named searches and the existing explicit price or ETA sorts keep ordinary ranking.
10. **How does Genie get a recommendation?** An explicit broad request triggers authenticated MCP discovery with opted-in ranking. Groq receives no full purchase history.
11. **How does the usual-dish flow resolve ambiguity?** It requires opt-in and at least two delivered purchases of one unique matching dish. Otherwise Genie asks for an exact dish.
12. **How does a basket copy stay safe?** The operation checks owner, cart identity and version, requires an empty basket and validates every new line at current prices inside one transaction.
13. **When can the reordered meal be placed?** Only after an independent user approval of a fresh preview. High-value placement requires its separate second decision.
14. **What distinguishes the allergen repairs?** The verified conflict path reads eligible and excluded catalogue metadata. The Hyderabad case required a missing-local-dish response because its requested dish exists only in other cities.
15. **How strong is the personalization evidence?** Three chronological synthetic labels reached the top five with personalization and none with ordinary ranking. This tests behavior in the fixture and does not estimate real customer satisfaction.

## Private push and deployment readiness

- Review the full official rerun and the documented remaining failures before any release decision.
- Run Gitleaks across the publication range and inspect generated reports and screenshots for sensitive context.
- Confirm the intended remote, branch and repository visibility with the owner before publishing.
- Back up the target database and apply the additive settings migration before rolling out the API.
- Check the deployed region's MCP origins, session settings and SSE proxy behavior with an isolated user.
- Verify strict opt-in, immutable order receipts and both independent approval stages against the deployed stack.
- Record a rollback procedure that preserves purchases and approval audit history.
