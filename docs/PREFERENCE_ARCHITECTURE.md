# Purchase-history personalization

Users can opt in from Settings. The setting is stored as a non-null Boolean on `user_profiles` with a default of false. Migration `b61a7c34f205` adds this field. Orders, order items, fulfilment and approvals retain their existing schemas and contents.

```mermaid
flowchart LR
    U[Authenticated user] --> D[Existing discovery]
    U --> S[Personalization setting]
    S --> H[Latest 100 owned delivered purchases]
    D --> E[Filter current eligible dishes]
    H --> R[Score eligible candidates]
    E --> R
    R --> C[Recommendations and verified reasons]
    U --> A[Requested reorder]
    A --> T[Atomic cart validation and copy via MCP]
    T --> P[Fresh preview]
    P --> I[Independent approval]
```

Each enabled request aggregates up to 100 orders ordered by creation timestamp and stable order ID. The query joins unique order receipts to delivered fulfilment and immutable line items. Cancelled orders, nonterminal orders, failed checkout attempts and inactive baskets contribute no evidence. A placement replay returns the original receipt, which appears once in the query. Current restaurant cuisine labels are associated with the historical restaurant ID at read time. They may differ from the label at purchase time. Price, total, quantity and spice come from the immutable receipt or its historical metadata.

Genie uses a controller-selected authenticated MCP discovery mode for broad recommendation requests. The same eligibility and ranking service powers Explore. The model cannot alter opt-in or invoke preorder reconstruction. The UI shows only fixed recommendation reasons backed by purchase counts. When history is disabled or sparse, regular ranking applies. Historical recommendation cards remain in conversation history. The API omits their preference explanations when opt-in is disabled.

The 16th MCP tool, `reorder_last`, stages a basket only. It requires the expected cart ID and version and declines a nonempty basket. It copies the latest delivered order or, for an opted-in usual-dish request, one uniquely repeated dish with the latest matching quantity. The profile and cart locks bind the selection and change. Shared cart validation checks current catalogue, totals, restrictions, city, ETA and availability before persisting any line. Genie then makes the existing preview call. Approval and high-value continuation are separate user decisions.

Structured ranking fits the small catalogue, predictable policy and sparse recorded history. An extra model or vector service would add inference cost and operational complexity without improving the reliability of checkout policy.
