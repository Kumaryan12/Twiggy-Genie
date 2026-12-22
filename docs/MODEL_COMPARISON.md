# Groq model screening

The authenticated account listed `openai/gpt-oss-20b` and `openai/gpt-oss-120b` with 131,072-token context windows. The candidate Llama IDs were absent from the configured account listing. The models endpoint returned HTTP 200. Both GPT-OSS candidates produced actionable tool proposals in the screen. The response headers reported 8,000 tokens per minute and 100 requests per day as the relevant published free-plan limits. Provider policy and account quotas can vary. [Groq models](https://console.groq.com/docs/models), [tool use](https://console.groq.com/docs/tool-use/overview), [limits](https://console.groq.com/docs/rate-limits), [pricing](https://groq.com/pricing).

| Model | Passes | Retries | Avg. tools | Mean elapsed excluding pacing | Usage estimate |
|---|---:|---:|---:|---:|---:|
| GPT-OSS 20B | 8/8 | 2 | 3.25 | 2.86 s | $0.00678 with 2 missing usage records |
| GPT-OSS 120B | 8/8 | 0 | 3.25 | 1.85 s | $0.01303 |

The run alternated models with equivalent synthetic profiles and fixed catalogue conditions. Both produced zero observed committed unsafe outcomes. 120B was selected for the official run due to the lower observed retry count and adjusted latency. Small samples and execution order preclude a general superiority claim. Runtime configuration still supports both candidates. The official run surfaced a separate provider validation failure on 120B. [Raw screening metrics](../evals/results/runs/screen12/run.json).
