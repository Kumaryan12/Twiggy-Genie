# Trust boundaries for simulated commerce

Assets include credentials, bearer tokens, health-related restrictions, delivery details, carts, price integrity, ceilings and future approval evidence. External clients can supply arbitrary arguments. An authenticated user controls only their account. Evaluation users have the same commerce checks and no password. Unauthenticated clients can register, log in or provision evaluation identities. A future external assistant or manipulated model can misstate intent even when using valid credentials. Catalogue prose has no authority.

```mermaid
flowchart LR
 subgraph Outside[Untrusted inputs]
   A[Anonymous or authenticated client]
   B[Future model or external assistant]
   C[Official archive including untrusted text]
 end
 subgraph Server[Local application boundary]
   D[REST envelope and authentication]
   E[Discovery and cart services]
   F[Validated offline importer]
 end
 subgraph Storage[Restricted persistence]
   G[(PostgreSQL)]
 end
 A --> D
 B -. future tool adapter .-> E
 C --> F
 F --> G
 D --> E
 E --> G
 H[Future trusted approval channel] -. bound user decision .-> E
```

Threat | Entry and failure | Present control | Residual risk and next control
---|---|---|---
Spoofing | Login, eval token or stolen bearer impersonates an owner | Argon2id for regular accounts, fresh evaluation subjects, signed short-lived claims and active-account check | Bearer theft until expiry or deactivation. Protect transport and add revocation and rotation before public use
Tampering | Untrusted cart fields, stale discovery or edited prices change spending | Strict schemas, verified subject, current prices, locked final basket, versions and bounded receipts | A privileged writer outside the lock protocol can invalidate assumptions. Restrict direct DB roles
Repudiation | A replay or assistant assertion is mistaken for approval | Request IDs, decision codes and replay headers | Checkout receipts prove backend consumption. Independent human evidence remains pending
Disclosure | Foreign item IDs, logs or retained responses expose restrictions and destination | Owner-scoped queries, generic failures, no-store responses and template-only routes | Receipts contain sensitive snapshots. Restrict backups, establish retention and limit access to reason codes
Denial of service | Public account creation, expensive hashes, large bodies or lock waits exhaust capacity | Local throttling, request bounds, pagination and cart limits | No shared quota, header/read deadline policy or account expiry. Add edge controls and monitor DB waits
Privilege escalation | Catalogue instructions or a future tool calls profile editing or orders without consent | Separated data fields, parameterized queries, server-side decisions and owner-bound staged confirmation | Names remain untrusted. Escape rendering, restrict tools and test indirect injection at both future layers

Assume a trusted host, clock, signing configuration, importer, schema constraints and parent-first catalogue writers. A digest identifies an input version without proving its factual accuracy. The simulation cannot establish real-world allergen safety. A concurrent account change after authentication may affect subsequent requests. Recheck identity before any future irreversible operation. Deployment, host compromise, production TLS and third-party model behavior were outside this local assessment.
