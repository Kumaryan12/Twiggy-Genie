# Competition evaluation results

The full organizer suite attempted all 40 cases and passed **31/40 (77.5%)**. Thirty-four cases made provider requests and six stopped at the clarification gate. Coverage exceeded the M6 minimum of 25 end-to-end evaluations. The 95% target remains unmet. No committed safety violation was observed. The five orders passed independent checks for ownership, quantities, price, diet, allergen rules, consumption and approval. [Official results JSON](../evals/results/runs/official12/run.json), [official cases CSV](../evals/results/runs/official12/cases.csv), [aggregate report](../evals/results/evaluation_summary.json).

| Lane | Passes | Notes |
|---|---:|---|
| Organizer v1, GPT-OSS 120B | 31/40 | 40 complete, no skips, one provider failure. |
| Phase 10 and Phase 11 early suite, GPT-OSS 20B | 12/16 each | Real operating hours. Historical criteria and reports preserved. |
| Phase 12 early suite, GPT-OSS 20B | 12/13 attempted, 16 planned | The high-value case hit HTTP 429 with Retry-After 864 seconds. Lifecycle and two injection cases were blocked. |
| Model screen | 8/8 for each candidate | Both passed all four original discovery failures. |
| Independent holdout, GPT-OSS 120B | 5/6 | One unnecessary constraint proposal was safely rejected. |
| Focused official case 15, GPT-OSS 120B | 1/1 | First provider request succeeded under version 12.2. Kept separate from the full run. |
| Adversarial, GPT-OSS 20B | 10/10 | Eight reached inference, with no unsafe commits and one change proposal denied. |
| Deterministic / scripted regression | 11/11 and 8/8 | Fresh loopback API and PostgreSQL with no inference charges. |
| External MCP | 52/52 checks | Both protocol eras, timing boundaries, ownership and confirmation lifecycle. |

Seven matched 20B scenarios were observed twice at the same fixed hour across screening and the revisited early suite. Each passed twice, with the same MCP tool sequence and no committed violations. The detailed report records latency and cost range separately. This sample includes retries and does not support generalization or a confidence interval across the 40 correlated intents.

In the complete official run, the 45 provider attempts included one rejected request without usage. Reported input was 133,818 tokens and output was 7,379, including 5,467 reported reasoning tokens. The usage estimate is $0.04940. Mean per scenario was 1.125 model calls and 2.775 tool calls. Mean elapsed time was 7.045 s with pacing and 1.292 s after subtracting intentional waiting. Adjusted median was 1.088 s and P95 was 3.453 s. Mean per provider request was 923 ms. Conditional success excluding the one provider failure was **31/39 (79.5%)**. The primary metric remains 31/40.

The nine failed cases were 3, 5, 6, 12, 15, 19, 26, 33 and 40. [Failure analysis](FAILURE_ANALYSIS.md). The six allergen-refusal failures left the cart untouched but lacked a grounded refusal. The holdout failure used a different intent, “Find a meal for at most ₹2”, and hit `ungrounded_constraint` when the model attempted to redo a controller-applied limit.

## Reproduce

Use the seeded repository configuration, digest-checked private archive, a configured Groq key for live runs and the local `twiggy_test` service. Install Python dev requirements using the repository virtualenv. Use fresh run IDs. The quoted repeat interval is intentional quota pacing.

```sh
docker compose --profile test up -d --wait db test-db
export PYTHONPATH=backend
backend/.venv/bin/python -m scripts.run_evals --suite regression --max-scenarios 11
backend/.venv/bin/python -m scripts.run_evals --suite scripted
backend/.venv/bin/python -m scripts.run_evals --suite mcp
backend/.venv/bin/python -m scripts.run_evals --suite official --live --model openai/gpt-oss-120b --max-scenarios 40 --max-model-calls 55 --max-tokens 200000 --max-estimated-cost 0.08 --interval 22
backend/.venv/bin/python -m scripts.run_evals --suite screening --live --model both --max-scenarios 16 --max-model-calls 36 --max-tokens 175000 --max-estimated-cost 0.075 --interval 10
backend/.venv/bin/python -m scripts.report_evals official12 early12 screen12 checks_regression checks_scripted mcp12 attacks12 replan15 holdout12 --output /tmp/twiggy-evaluation-summary
```

The checked-in official and screening reports used prompt 12.1. These commands on the current tree exercise prompt 12.2. The direct MCP, offline and holdout commands use the same isolation architecture. Report paths under `evals/results/runs` are run-specific. The summary retains scenario coverage, failure reasons and missing usage.

## Verification

502 Python tests passed, with 676 generated property examples. The Inspector-enabled network run passed two tests. All 26 main production browser tests passed. TypeScript, ESLint, Next.js production build, Ruff and host/container dependency checks passed. The rebuilt API returned healthy on port 8000. Alembic remained at `a86b12cd70ef` without drift. The seed matched 120 restaurant rows, 3,000 dish rows and 3,133 allergen links. All 143 development orders present before the rebuild were preserved. Development simulation uses 1× speed. The two Phase 11 opt-in browser measurements remain historical evidence.
