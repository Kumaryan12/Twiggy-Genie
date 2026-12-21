# Phase 5 security audit · 21 December 2026

## Scope and method

Starting point 7a85649 passed 206 Python tests. Reviewed the REST adapters, validators, policy and persistence paths, importer, credentials, logs, configuration, dependency manifests, container and CI. Ran focused regression assertions against the original implementation (nine failures and one passing null-input control), then against 956e444 and the final tree. Tests use local PostgreSQL with disposable schemas. No development catalogue edits, production traffic, external target testing or real purchases. Live checks created only local evaluation data. Severity reflects likely consequences in this simulation.

## Reproduced findings

Each row names a test in backend/tests/security/test_boundaries.py. Run the README suite or select a row with `backend/.venv/bin/python -m pytest -q --tb=line backend/tests/security/test_boundaries.py -k test_recovery_scope`. All nine failed before correction and passed afterward. Procedures refer to local synthetic inputs.

ID and severity | Component, precondition and reproduction | Expected and observed before fix | Cause and correction applied | Verified regression and residual limit
---|---|---|---|---
G-01 Medium | Discovery with active Jain, tree-nut and ₹300 order constraints. Inspect D0001 as a veg user | Should disclose ineligibility. Detail said eligible even though cart rejected | Discovery only read saved policy. Read active constraints and exclusions with profile and intersect them before filtering | test_temporary_policy_discovery passed for search, menu, ID and add. Single-unit eligibility still cannot predict a cumulative basket
G-02 Low | Policy function, feed an unsupported source tag with an egg exclusion | Should decline. Raised ValueError | Unhandled normalization error. Reject malformed tag collections and members conservatively | test_allergen_data passed. Synthetic malformed source only, absent in official rows
G-03 Medium | Keyed D0003 add, save gluten exclusion, repeat original command | Historical success should be distinguishable. Original valid snapshot returned without a replay marker | Receipt shortcut lost provenance. Expose Idempotency-Replayed and log the decision | test_replay_signal passed. Caller must still refresh and respect the header
G-04 Medium | Evaluation provisioning with repeated allergens members, first egg then empty | Should reject ambiguity. HTTP 200 accepted the last list | Ordinary JSON parsing collapsed duplicate names. Check object pairs before model parsing | test_duplicate_keys passed. A client can still deliberately declare an empty list
G-05 Low | POST 18,000 whitespace bytes to evaluation | Should reject by size. Reached validation and returned 422 | No application body bound. Check length and actual streamed bytes before parsing | test_body_cap and test_profiles passed with 413. Resource exhaustion was never demonstrated
G-06 Low | Authenticated profile address containing embedded NUL | Should be a client error. Returned 500 | JSON text passed through to incompatible database text handling. Reject NUL and invalid Unicode at ingress | test_invalid_text passed with 422. Does not establish safety of every downstream renderer
G-07 Low | Authenticated profile GET with owner_id | Should reject protected field. Returned 200 for the caller's own profile | Unmodelled query ignored. Reject query arguments on routes without query contracts | test_protected_query passed. No foreign data observed
G-08 Low | Search with two max_total values, 100 then 900 | Should reject ambiguity. Returned 200 using last scalar | Query decoding selected one value. Reject duplicate scalars while retaining repeated exclusions | test_duplicate_scalar passed. Saved and cart caps remained binding before the fix
G-09 Low | ₹2,000 cart with D0003 and D0005. Exclude gluten then swap valid D0005 to two D0006 | Partial repair should target the problem. Swap succeeded while unrelated D0003 remained invalid | Replacement safety was checked without checking the original target. Compare both baskets with locked inputs and one timestamp | test_recovery_scope passed with 409 and unchanged basket. No incompatible addition or overspend was observed

These were enforcement, input handling and response provenance defects. No demonstrated credential compromise, cross-owner read, over-budget write, remote execution or real-world harm. Hypothetical failures and deployment assumptions are separate in the [threat model](THREAT_MODEL.md).

## Control review

- **Identity.** security.authenticate verifies HS256 with a fixed allowlist, issuer, strict audience, expiry, issued-at, subject and token ID. Required claims and a live active UUID account are checked. Invalid credentials are generic. Argon2id protects regular passwords and the database enforces passwordless evaluation accounts. A missing or shorter than 32-byte trimmed secret fails signing. Length cannot prove entropy. Default TTL is 60 minutes. Profile PATCH allows the owner to intentionally edit saved settings. A general-purpose future tool must never inherit that authority.
- **Evaluation.** POST /api/eval/token accepts diet, allergens, city and whole-rupee budget without prior authentication and returns only token. Eight simultaneous identical requests produced eight subjects. Per-process sliding 60-second windows per client host permit 20 signup, 30 login and 180 evaluation attempts, with up to 4,096 tracked hosts per limiter. The controlled 429 test checks Retry-After on window exhaustion. Shared NATs, restarts and replicas limit accuracy. Plan shared rate enforcement, edge limits and retention for accumulated evaluation identities.
- **Data boundaries.** RequestLimits checks 16 KiB actual and declared body length, 4,096 query bytes, 512 path characters on API routes, scalar ambiguity, duplicate authorization headers, malformed JSON, non-finite values and invalid text. Schemas forbid extra fields. Search uses SQLAlchemy expressions and bound values with literal substring semantics. Search strings, coordinates, pagination, paired points and conflicting bounds are checked. GET and DELETE bodies are rejected. Body buffering and repeated parsing are bounded per request. HTTP header limits, slow clients and aggregate load still need edge controls.
- **Commerce.** See [policy semantics](GUARDRAILS.md) and [lock order](CART.md). Whole-rupee inputs stop at 21,474,836 to fit signed integer paise. Positive database prices, Python integer multiplication and sums, 1–20 per line, 20 lines and 100 units bound normal operations. Delivery and extras are zero. Add, increase and swap validate the proposed basket with fresh prices, tags, hours and ETA. Removal, reduction, tightening and clearing allow explicit recovery. A failed receipt insert rolls back the mutation. No unkeyed automatic retries. Existing link locks cannot lock absent rows. Parent coordination is required of every writer. Discovery is advisory across multiple statements.
- **Text and logging.** Description columns are deferred and omitted from typed views. Names and cuisine are JSON data and can affect literal search, never authority. Existing tests vary the eight flagged descriptions and a control. test_display_data varies names, cuisine and dish description in a rollback transaction, including markup and instructions about owners, diet, allergens, time, price, quantity, budget, destination and consent. Only the backend was exercised. Future HTML must escape text. Run model and tool injection evaluations when both exist. Errors omit raw values and SQL details. Log templates, request ID, operation, decision, validation reasons, status, timing and applicable SQLSTATE. Restrict access because reason codes can imply sensitive conditions. No permanent audit ledger.
- **Infrastructure.** Compose uses loopback host ports and distinct dev and test databases. The API runs as UID 10001 without raw access logging. Local secret files and raw archives are ignored. Example values must be replaced. CI uses read-only contents permission, digest verification, ephemeral loopback PostgreSQL, dev requirements and frontend checks. Predictable job credentials are appropriate only to isolated runners. Version tags for actions and images remain mutable. Pin digests and review host, OS packages, HTTPS, origin allowlists, least-privilege credentials and secret rotation before deployment. No remote CI run or container OS scan was performed.

## Verification record

- Final local run passed 242 pytest cases in 12.31 s, including 36 dedicated security cases. Classify existing official ID and description checks separately from independent boundary/contract tests, generated properties and contention tests. Live G01–03 are catalogue-derived, G04–13 independent. These are backend checks only.
- Hypothesis 6.177.1 with sortedcontainers 2.4.0 is pinned for development. Deterministic generation with no example database produced 100 passing examples each for permission intersection, growing exclusions, money, monotonic constraints and ETA. PostgreSQL added 24 generated command sequences and 32 generated diet admissions. Total 556 successful examples across seven properties, zero failures and 55 discarded draws. Examples are separate from pytest counts. Sequences check persisted state, version, retries, totals, failed additions and recovery inside rollback-only outer transactions.
- The initial 16/32-worker tests broke barriers because the test pool provided 15 sessions. Four race cases failed. The test-only pool now permits 32 sessions with bounded acquisition, statement and lock waits. Another full run hit 429 across shared test addresses (5 failures, 26 setup errors). Separate fixture addresses and an explicit same-client throttle test resolved this without changing the real limit. The first G-09 setup was blocked by its ₹1,000 cap. Raising only the test budget isolated the repair defect.
- Ruff 0.17.8 passed after import, type annotation, literal and naming cleanup. No migration operations changed. Host and container pip check passed. Alembic check found no drift at 115318c1affc. Schema migration round trips ran only in generated test schemas. A read-only comparison matched every development restaurant and dish column and all tag links to the imported archive (120, 3,000 and 3,133). Docker Compose validation, existing API rebuild and health passed. Frontend lint, typecheck, production build and both Playwright viewport tests passed.
- pip-audit inspected 40 runtime pins and two additional development pins with no skips or known advisories. npm audit reported zero across the web lockfile. No advisory-driven upgrades. Gitleaks 8.30.1 scanned indexed content and local Git history with redaction. The history scan flagged two generic-key matches at 2438c51 in backend/tests/security/test_properties.py lines 154 and 163. Both were references to a local item UUID variable next to public dish IDs. Renamed the variable to line_id for clarity. The final index scan was clean. No credentials identified. History is preserved and the raw history scan can still return exit 1 for these false positives. These tools cannot prove absence of vulnerabilities or secrets. Do not publish raw scanner output.

### Local timings

Apple M5, 16 GiB, macOS 26.7.3, Docker PostgreSQL 17.11. [Sequential HTTP, policy and overall runner measurements](GUARDRAIL_AUDIT_RESULTS.md) include sample sizes and percentiles. The 13 scenario calls include three successful HTTP responses, one of which was a replay. Ten expected refusals preserved the carts. The full run is a single wall-clock observation.

The following separate test run used one synchronized burst per row. Timings in milliseconds include local PostgreSQL transport, independent session setup, barrier, lock waiting and completion, excluding HTTP. P95 uses nearest rank.

Workload | Workers and samples | Mean | Median | P95 | Observed outcome
---|---:|---:|---:|---:|---
First cart ₹1,000 cap | 8 | 66.097 | 65.526 | 95.591 | 2 accepted, 6 refused
Same cap | 16 | 80.534 | 78.354 | 122.925 | 2 accepted, 14 refused
Same cap | 32 | 161.632 | 166.347 | 237.879 | 2 accepted, 30 refused
First cart same key | 16 | 48.587 | 47.247 | 59.769 | One increment
20 lines, 99 units | 8 | 13.505 | 13.671 | 19.160 | One increment, 7 size errors
Set, swap, clear and tighten at v1 | 16 | 43.845 | 43.070 | 55.588 | One change, 15 version conflicts

Two separate writer/reader pairs used pg_blocking_pids to verify blocking with an intentional 100 ms hold. From observation through rejection the profile and price cases took 114.969 and 117.612 ms respectively (n=2, mean and median 116.291 ms, P95 117.612 ms). These include release and validation. Both saw the committed change. No unexpected DB errors in the verified run. A simulated 40001 during receipt insertion exercised the 503 path. No claim of sustained throughput, exhaustive scheduling or natural deadlock reproduction.

### Repeatable checks

Use the [README](../README.md) with the official ZIP and disposable local PostgreSQL. Use separate tool environments for scanners. The index export below excludes local untracked inputs. Keep the temporary directory private.

```sh
pip-audit -r backend/requirements.txt --no-deps --disable-pip
pip-audit -r backend/requirements-dev.txt --no-deps --disable-pip
(cd apps/web && npm audit)
gitleaks git --redact=100 --log-opts="--all" --no-banner .
scan_dir=$(mktemp -d)
git checkout-index --all --prefix="$scan_dir/"
gitleaks dir --redact=100 --no-banner "$scan_dir"
git ls-files .env 'data/raw/*'
```
