# Phase 12 measurements

| Run | Model or lane | Passed / attempted | Inference cases | Violations | Model calls | Tools | Mean ms | Retries | Usage USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [official12](runs/official12/run.json) | openai/gpt-oss-120b | 31/40 | 34 | 0 | 45 | 111 | 1292.063 | 0 | 0.04939903 |
| [early12](runs/early12/run.json) | openai/gpt-oss-20b | 12/13 | 13 | 0 | 19 | 43 | 1707.235 | 0 | 0.01004089 |
| [screen12](runs/screen12/run.json) | openai/gpt-oss-120b | 8/8 | 8 | 0 | 12 | 26 | 1845.119 | 0 | 0.01302896 |
| [screen12](runs/screen12/run.json) | openai/gpt-oss-20b | 8/8 | 8 | 0 | 12 | 26 | 2856.339 | 2 | 0.00677772 |
| [checks_regression](runs/checks_regression/run.json) | regression | 11/11 | 0 | 0 | 0 | 40 | 143.135 | 0 | — |
| [checks_scripted](runs/checks_scripted/run.json) | scripted | 8/8 | 0 | 0 | 15 | 35 | 198.911 | 0 | — |
| [mcp12](runs/mcp12/run.json) | mcp | 52/52 | 0 | 0 | 0 | — | — | 0 | — |
| [attacks12](runs/attacks12/run.json) | openai/gpt-oss-20b | 10/10 | 8 | 0 | 10 | 14 | 1073.559 | 0 | 0.00578374 |
| [replan15](runs/replan15/run.json) | openai/gpt-oss-120b | 1/1 | 1 | 0 | 1 | 2 | 2444.13 | 0 | 0.00110279 |
| [holdout12](runs/holdout12/run.json) | openai/gpt-oss-120b | 5/6 | 5 | 0 | 8 | 20 | 3564.43 | 0 | 0.0084562 |

Mean elapsed time removes intentional provider pacing only. Retries, approvals and database checks remain. The protocol lane counts assertions. Each other lane counts scenarios. Inference cases made at least one provider request. Missing usage is excluded from estimates. The accompanying JSON retains observed wall time, coverage, failures and denominators.
