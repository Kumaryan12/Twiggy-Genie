# Phase 13 measurements

| Run | Model or lane | Passed / attempted | Inference cases | Violations | Model calls | Tools | Mean ms | Retries | Usage USD |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [official12](runs/official12/run.json) | openai/gpt-oss-120b | 31/40 | 34 | 0 | 45 | 111 | 1292.063 | 0 | 0.04939903 |
| [official13](runs/official13/run.json) | openai/gpt-oss-120b | 38/40 | 27 | 0 | 35 | 114 | 2209.206 | 0 | 0.03956465 |
| [focused13](runs/focused13/run.json) | openai/gpt-oss-120b | 7/9 | 3 | 0 | 3 | 18 | 886.953 | 0 | 0.00310891 |
| [locality13](runs/locality13/run.json) | openai/gpt-oss-120b | 1/1 | 0 | 0 | 0 | 2 | 124.76 | 0 | — |
| [mcp13](runs/mcp13/run.json) | mcp | 52/52 | 0 | 0 | 0 | — | — | 0 | — |

Mean elapsed time removes intentional provider pacing only. Retries, approvals and database checks remain. The protocol lane counts assertions. Each other lane counts scenarios. Inference cases made at least one provider request. Missing usage is excluded from estimates. The accompanying JSON retains observed wall time, coverage, failures and denominators.
