# Phase 11 verification

Loopback checks used the existing seeded compose stack and production Next.js build. The official catalogue check matched 120 restaurants, 3,000 dishes and 3,133 allergen links. The forward migration from f08c4a19de31 to a86b12cd70ef retained all 87 preflight development order IDs. Downgrades and chain tests used disposable schemas. Alembic reported no drift. The Docker API was rebuilt on its existing port and restored to 1×. Host and container pip checks, Ruff, TypeScript, ESLint and production build passed.

| Check | Observation |
|---|---|
| Python | 490 passed in 38.55 s, including checkout, races, migrations, streaming, security and MCP. 676 generated examples counted separately. |
| Inspector | Two network tests passed with Inspector enabled. The official SDK also exercised both protocol versions. |
| Main Playwright | 22 existing and 4 streaming checks passed in 19.7 s. A prior rerun raced logout navigation. The test now waits for home before opening login. |
| Opt-in Playwright | Two passed in 27 s. One real Groq turn with mid-flight reload and one 120× delivery reached the browser through the production gateway. |
| Restart | ₹2,058 preview, ordinary decision, zero orders, Docker restart, matching child resource and replay, then separate second decision and exactly one order. |
| Provider | [Results and limitations](AGENT_RELIABILITY.md). Mocked retries count only as Python tests. |

The [live screenshot](screenshots/stream/live.png) shows processing. The [desktop](screenshots/stream/trace-1440.png) and [mobile](screenshots/stream/trace-390.png) captures show readable activity from synthetic sessions. Tests cover external cancellation, fallback, logout, one POST across reload, separate high-value decisions and interrupted subscription. The live Groq reload used desktop. Mobile exercised the deterministic command route. The restart check covered a pending second decision, not an active paid inference.

## Measurements

All values in milliseconds. P95 uses nearest rank. These are small local samples. [Direct audit](../evals/results/stream_audit.json) used one add and nine cart commands without inference. Times start at POST except replay and concurrent reads, which start at GET. [Browser measurements](../evals/results/stream_browser.json) use a cloned response reader and the host wall clock for cross-process differences.

| Measure | n | Mean | Median | P95 |
|---|---:|---:|---:|---:|
| First direct event | 10 | 47.49 | 46.39 | 62.68 |
| First direct tool start | 10 | 160.92 | 171.35 | 175.94 |
| Terminal event | 10 | 173.66 | 171.81 | 189.57 |
| MCP dispatch total per command | 10 | 6.10 | 4.57 | 19.45 |
| Server journal span | 10 | 52.04 | 49.31 | 78.41 |
| Resume to first event | 10 | 4.90 | 4.87 | 6.06 |
| Resume to last event | 10 | 4.95 | 4.91 | 6.10 |
| Four simultaneous completed-turn subscribers | 4 | 13.72 | 13.83 | 16.99 |
| Journal timestamp to browser | 4 | 106 | 117.5 | 129 |
| Tracking recorded time to browser | 4 | 296.75 | 62.5 | 1001 |
| Live suite provider time per scenario | 16 | 1627.26 | 1386.09 | 3440.04 |
| Live suite traced graph MCP per scenario | 16 | 26.89 | 29.38 | 58.57 |
| Entire live scenario | 16 | 1829.81 | 1607.96 | 3905.66 |

One live menu turn showed its first event at 75 ms, first tool start at 198 ms and visible progress by 286 ms. Reload observed its first event at 51 ms and cards by 823 ms from navigation, with eight events and one submission. Visibility checks include test scheduling and rendering. The journal span includes execution and database work. Provider timing includes network and backoff. Traced graph dispatch excludes independent decisions. The automated decision interval of 1762.83 ms included the restart. Pure rendering CPU, inference-only time, isolated journal write cost and human decision time were not measured. No external proxy or sustained load test was run.

## Repeat on a seeded local stack

Use the ignored environment file described in [setup](../README.md). The audit creates simulated accounts and orders, overwrites reports and restarts the local API. The live driver and opt-in browser test spend provider quota. Screenshot capture replaces synthetic images. Use R001 opening hours.

```sh
docker compose --profile test up -d --wait db test-db
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/alembic current && .venv/bin/alembic check && .venv/bin/python -m pip check)
ORDER_SIMULATION_SPEED=1 docker compose up -d --build api
curl -fsS http://127.0.0.1:8000/health
docker compose exec -T api pip check
backend/.venv/bin/python -m pytest -q --tb=line --hypothesis-show-statistics
(cd apps/web && npm run typecheck && npm run lint && npm run build)
(cd apps/web && TWIGGY_E2E=1 TWIGGY_STREAM=1 npm test -- --workers=2)
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_stream_audit --restart
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_genie_eval --live --interval 23
ORDER_SIMULATION_SPEED=120 docker compose up -d --force-recreate api
# Wait for /health before starting Playwright.
(cd apps/web && TWIGGY_STREAM=1 TWIGGY_CAPTURE=1 TWIGGY_GROQ=1 TWIGGY_FAST=1 npm test -- stream.spec.ts -g 'real incremental|simulator advances')
ORDER_SIMULATION_SPEED=1 docker compose up -d --force-recreate api
```

The opt-in tests write /tmp/t11-browser.json and /tmp/t11-tracking.json. The checked-in browser report combines these samples with the live scenario timings. Review artifacts before committing.

## Twelve walkthrough questions

1. **What starts work?** An authenticated turn POST claims the conversation and persists the first event. A GET only observes.
2. **What prevents double execution?** Owner locking and the stable client message ID resolve retries to one turn.
3. **How does an observer resume?** Request events after the last applied sequence, or supply the scoped Last-Event-ID.
4. **Why use fetch?** The browser sends the existing session-binding headers with a streaming response reader.
5. **How do tool labels remain trustworthy?** A fixed registry maps allowlisted dispatches to labels and validates the stored payload.
6. **Why wait for the whole proposal?** Complete inputs undergo schema validation before MCP receives a call.
7. **What survives a crash?** The journal, protected decisions and authoritative commerce state persist. An expired unfinished claim becomes interrupted.
8. **What if publication fails after a mutation?** Read current state and use the existing operation identity for supported reconciliation. Avoid replaying the graph.
9. **Can a replay approve an order?** No. Only an explicit authenticated decision can claim a pending resource.
10. **How is a second decision enforced?** The placement challenge issues a different protected resource and leaves the order absent until approval.
11. **How does tracking avoid lost updates?** The owned timeline supplies its cursor and the next read retrieves every committed later sequence.
12. **What limits slow subscribers?** Bounded snapshots, send backpressure, per-process connection caps and deadlines bound each stream. See [security](STREAMING_SECURITY.md).
