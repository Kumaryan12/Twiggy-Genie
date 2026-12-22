# Personalization evaluation

The local quality audit built real synthetic orders through authenticated MCP in a disposable PostgreSQL schema. It placed and delivered each training receipt before querying both ranked lists, then placed the one scripted holdout purchase. No held-out receipt was present during recommendation. The three labels were repeated dishes chosen to exercise the G2 behavior. All queries used the fixed catalogue clock and identical current eligibility policy. [Sanitized measurements](../evals/results/preferences13.json).

| Ranking | Hit@5 | Precision@5 | Recall@5 | NDCG@5 | Eligible returned |
|---|---:|---:|---:|---:|---:|
| Ordinary | 0/3 | 0% | 0% | 0.000 | 15/15 |
| History | 3/3 | 20% | 100% | 1.000 | 15/15 |

The personalised match ranked first for each deliberately repeated dish. These labels test expected behavior on known synthetic timelines. No claims about customer relevance or satisfaction follow from this evaluation. A frequency-only ranking arm was not executed.

## Aggregation timings

Each point uses 15 warm measurements with a separate SQLAlchemy session. The scope includes the DB round trip and Python aggregation. It excludes profile lookup, discovery, HTTP and rendering. P95 uses nearest rank, which is the largest observation with 15 samples.

| Delivered orders | SQL queries per aggregation | Mean ms | Median ms | P95 ms |
|---:|---:|---:|---:|---:|
| 0 | 1 | 0.891 | 0.738 | 2.822 |
| 1 | 1 | 0.876 | 0.860 | 1.106 |
| 10 | 1 | 0.821 | 0.802 | 0.995 |
| 50 | 1 | 1.031 | 0.976 | 1.635 |
| 100 | 1 | 1.245 | 1.220 | 1.532 |

No caching was introduced. When disabled, the aggregation skips the historical query. These results are local single-user sample timings and do not establish throughput at scale.

## Browser evidence

The two opt-in browser tests used fresh accounts in the production Next.js build and the local Docker API. They exercised cold start, a strict opt-in setting, actual purchases that advanced to DELIVERED in a temporarily accelerated simulator, history reasons, spending restrictions, fresh reorder approval and opt-out. Afterward the API returned to 1×. [Desktop screenshot](screenshots/preferences/recommendation-1440.png) · [Mobile screenshot](screenshots/preferences/recommendation-390.png).

## Reproduce

Use the existing seeded loopback stack and private digest-checked official archive. The ranking audit uses disposable test data. The optional browser command creates simulated orders on the local API.

```sh
docker compose --profile test up -d --wait db test-db
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/alembic check)
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_preferences_audit --output /tmp/twiggy-preferences.json
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_evals --suite mcp
backend/.venv/bin/python -m pytest -q --tb=line --hypothesis-show-statistics
(cd apps/web && npm run typecheck && npm run lint && npm run build)
ORDER_SIMULATION_SPEED=1 docker compose up -d --build api
(cd apps/web && TWIGGY_E2E=1 TWIGGY_STREAM=1 npm test -- --workers=2)
ORDER_SIMULATION_SPEED=1800 docker compose up -d --force-recreate api
# Wait for /health before running the accelerated tests.
(cd apps/web && TWIGGY_PREFERENCES=1 TWIGGY_CAPTURE=1 npm test -- preferences.spec.ts)
ORDER_SIMULATION_SPEED=1 docker compose up -d --force-recreate api
```

The official comparison uses the same synthetic profiles and ₹500 source-default rule as Phase 12. Official identities start fresh and opted out. Reproduce the complete bounded rerun with the following command.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_evals --suite official --model openai/gpt-oss-120b --live --max-scenarios 40 --max-model-calls 55 --max-tokens 200000 --max-estimated-cost 0.08 --interval 22
```
