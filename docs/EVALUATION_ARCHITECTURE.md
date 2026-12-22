# Competition evaluation architecture

The Phase 12 runner submits organizer and independent intents through the existing Genie API and verifies outcomes against PostgreSQL and the official catalogue. It runs on an OS-assigned loopback port with a separate migrated schema in the dedicated local `twiggy_test` database. Each scenario starts with a fresh evaluation identity. The runner drops its own schema on normal shutdown. The daemon and existing development schema are independent.

```mermaid
flowchart LR
    A[Verified local dataset] --> B[Typed scenarios]
    B --> C[Evaluation driver]
    C --> D[FastAPI and LangGraph]
    D --> E[Groq]
    D --> F[Authenticated MCP]
    F --> G[(Disposable PostgreSQL schema)]
    C --> H[Independent decision driver]
    H --> D
    G --> I[Outcome assertions]
    A --> I
    I --> J[JSON and CSV evidence]
    E --> K[Meter and sanitized metadata]
    K --> J
```

| Component | Responsibility |
|---|---|
| `evals/scenarios.py` | Preserves source IDs, order, messages, profile fields and expected behaviors. Adds evaluator policy separately. |
| `evals/lab.py` | Migrates and seeds isolated state, configures the process-local clock, reserves quota and captures metadata. |
| `evals/oracle.py` | Enumerates eligible open dishes without using ranking or model output. |
| `evals/scoring.py` | Checks live cart and owned receipts, drives independent approvals, assigns outcomes. |
| `evals/direct.py` | Runs the external MCP protocol checks and in-process scripted or synthetic fixtures. |
| `scripts/run_evals.py` | Plans a bounded run, writes atomic checkpoints, resumes untouched scenarios and compares completed runs. |
| `scripts/report_evals.py` | Renders saved measurements without contacting Groq or the database. |

The actor receives the original user text and its usual runtime context. For a purchase that yields eligible choices, the simulator may select the first valid displayed recommendation with the requested quantity, then request a preview of the already-valid cart. Every decision goes through the authenticated API. The scorer rejects absent, contradictory, expired or mismatched previews. High-value checkout needs two distinct resources.

The server-side clock uses 2032-01-02 19:00 IST, with both the catalogue's published hours and its explicit availability flags in effect. Direct MCP checks advance the clock for selected cases. The automatic fulfilment worker is disabled. Authentication still uses wall time. The lab changes time only in its own Python process.
