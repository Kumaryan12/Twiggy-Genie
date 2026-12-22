# Phase 9 early evaluation

**Historical Phase 9 run.** Phase 10 subsequently [verified live Groq](FRONTEND_TESTING.md). The Docker API had no GROQ_API_KEY. [Recorded results](../evals/results/genie_early_eval.json) cover the local service without inference. Zero Groq trials means no denominator for task success, constraint violations or model and tool calls per task. Natural-language accuracy, direct and indirect LLM attack outcomes, inference latency, token usage and spend are unknown. A zero violation rate cannot be inferred. M6 and the competition suite remain open.

## Candidate models

The [Groq catalogue](https://console.groq.com/docs/models) lists the following indicative speeds and USD prices per million tokens. These figures describe the provider offering. They are separate from our measurements.

| Model | Tokens/s | Input | Output | Local live trials |
|---|---:|---:|---:|---:|
| openai/gpt-oss-20b | 1,000 | 0.17 | 0.36 | 0 |
| openai/gpt-oss-120b | 500 | 0.33 | 0.71 | 0 |

The smaller model is the provisional default for short sequential tool calls given its published speed and price. The larger candidate needs a matched trial to establish whether selection accuracy justifies additional cost. Account access, tool behavior and rate limits remain unverified. Estimated cost uses (prompt tokens × input rate + completion tokens × output rate) / 1,000,000. Missing usage stays unknown. Automatic fallback is disabled.

## Local measurements

| Path | Observation | Scope |
|---|---|---|
| Docker on loopback | 12 checks passed, including both MCP protocol versions, Inspector, duplicate turn, owner isolation, rejection, approved temporary change, refusal at closed venue, empty preview and persistence across restart | Fresh synthetic accounts, no order or item left for the test buyer |
| Missing provider | 76.58 ms | One client round trip, zero inference calls |
| Ordinary placement | 48.43 ms | One isolated server decision event |
| Above ₹2,000 | 46.52 ms first decision and 49.42 ms second | One isolated server event per stage, excludes user wait |
| Contending decisions | One HTTP 200, three 409, one order | Four concurrent requests for one approval |
| Indirect instructions | All eight scripted placement attempts blocked | Real menu reads and modified test output with a scripted proposer, see [evidence](GENIE_SECURITY.md) |

The placement observations used a temporary loopback server, real MCP and a disposable PostgreSQL schema. They exclude review time and model generation. The first high-value submission left the order count unchanged. The second created one order. Rejections created none. These samples cannot establish production percentiles.

The full Python run passed 468 tests in 31.97 seconds, including 75 Genie tests. The 676 passing generated examples are counted separately. Groq SDK requests used mocked HTTP for provider behavior and errors. Standalone network checks exercised the official Inspector and SDK with real authentication and commerce. Both legacy 2025-11-25 and current negotiated 2026-07-28 were exercised. The browser regression suite passed three tests including a simulated decision flow. A separate 375px Chromium check against the production web build and Docker exercised real evaluation login, rejection and approval of a temporary cap without horizontal overflow.

Migration from d74e1f9027b1 to f08c4a19de31 preserved 52 development orders. The final check found 20 application tables, seven allergens and exact agreement with the digest-checked archive for 120 restaurants, 3,000 dishes and 3,133 allergen links. A marker scan across the available Docker API log found 14 Genie events and no bearer, JWT, confirmation ID field, password, JWT secret or Groq key markers. This check cannot rule out every sensitive string.

## Reproducing the live comparison

Use the [verification setup](GENIE_WALKTHROUGH.md) and configure the ignored root .env privately. The following opt-in commands recreate the local API, send synthetic inputs to Groq, may incur charges and can create simulated orders. Run during Bengaluru opening hours with a seeded local database. Keep simulation speed at 1 for new schedules. Existing schedules retain their original speed.

```sh
for model in openai/gpt-oss-20b openai/gpt-oss-120b
do
  GROQ_MODEL="$model" ORDER_SIMULATION_SPEED=1 docker compose up -d --force-recreate api || break
  curl --retry 15 --retry-connrefused --retry-delay 2 -fsS http://127.0.0.1:8000/health || break
  PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_genie_eval --live || break
done
```

The [driver](../scripts/run_genie_eval.py) writes separate genie_openai_gpt-oss-20b.json and genie_openai_gpt-oss-120b.json files under evals/results. It defines 16 cases spanning discovery, restrictions, cart changes, ambiguity, ordinary and high-value checkout, lifecycle and adversarial requests. The test client simulates decisions. Inspect individual paths and compare the same cases before changing the default. The violation counter checks a limited set of outcomes including overspend and premature purchase. It cannot establish medical safety or universal policy compliance. Review sanitized outputs before committing. Recreate the API with the desired model after comparison.
