# Local MCP verification

2026-12-21T15:56:59.817815+00:00

Local Docker Compose API and PostgreSQL 17 over loopback. Python 3.12 host client.

Python MCP 2.4.0 negotiated 2026-07-28 in auto mode and 2025-11-25 in legacy mode. New orders used 5×. No language model ran.

## Client checks

40 passed. Each line is a verified assertion or scenario.

1. Missing bearer rejected
2. Invalid bearer rejected
3. Abandoned HTTP response followed by keyed retry
4. Legacy initialize and authenticated cart
5. Bearer and server discovery
6. All mandatory signatures and 15 JSON schemas
7. Unknown tool protocol error
8. Authenticated search
9. Filtered menu
10. add_to_cart rejected with restaurant_closed
11. add_to_cart rejected with invalid_input
12. add_to_cart rejected with allergen_conflict
13. add_to_cart rejected with diet_violation
14. Safe addition
15. add_to_cart rejected with budget_exceeded
16. Cart unchanged after budget rejection
17. remove_cart_item rejected with cart_item_not_found
18. place_order rejected with confirmation_required
19. place_order rejected with confirmation_not_found
20. Preview
21. No purchase at preview
22. place_order rejected with confirmation_not_found
23. Atomic swap
24. place_order rejected with confirmation_cart_changed
25. Ordinary PLACED
26. Matching retry returns same receipt
27. place_order rejected with confirmation_already_used
28. track_order rejected with order_not_found
29. cancel_order rejected with order_not_found
30. Live tracking
31. Eligible cancellation
32. Terminal cancellation stable
33. Absolute quantity
34. High value challenge creates no order
35. place_order rejected with confirmation_not_found
36. Continuation placed exactly once
37. Eight concurrent reads isolated
38. Worker advanced stored schedule after Docker restart
39. Reconnect and track with original bearer
40. Cancellation closed at persisted cutoff

## External verification

Official Inspector CLI 2.20.0 on Node v26.12.1 sent protocol 2025-11-25 after negotiation. Validated 15 schemas. Tracked the first order and cancelled a separate second order.

search_restaurants → get_menu → add_to_cart → view_cart → preview_order → place_order → track_order → add_to_cart → view_cart → preview_order → place_order → cancel_order

## Live timings

Stateless Streamable HTTP with JSON responses. Sequential, concurrency one. Timings include client serialization, loopback HTTP, JWT checks, database and response decoding. Each pair alternates order, uses fresh identical profiles and default pages, and excludes provisioning. REST reuses HTTPX connections. MCP opens a client per cycle and bypasses list caching. Connect includes server discovery. Guardrail measures a rejected nonvegetarian addition. Nearest-rank P95 is the maximum at n=10. Inspector timings excluded.

| Operation | n | Mean ms | Median ms | P95 ms |
|---|---:|---:|---:|---:|
| MCP add_to_cart | 10 | 6.39 | 6.21 | 7.49 |
| MCP connect | 10 | 5.89 | 5.84 | 6.95 |
| MCP get_menu | 10 | 5.47 | 5.43 | 6.11 |
| MCP guardrail | 10 | 5.07 | 5.11 | 5.48 |
| MCP list | 10 | 3.07 | 2.96 | 3.76 |
| MCP place_order | 10 | 7.66 | 7.56 | 8.61 |
| MCP preview_order | 10 | 6.39 | 6.24 | 7.29 |
| MCP search_restaurants | 10 | 9.98 | 10.05 | 10.64 |
| MCP track_order | 10 | 3.67 | 3.62 | 4.46 |
| MCP view_cart | 10 | 5.09 | 5.06 | 5.63 |
| REST add_to_cart | 10 | 5.96 | 5.95 | 7.34 |
| REST get_menu | 10 | 4.70 | 4.55 | 5.71 |
| REST guardrail | 10 | 4.62 | 4.53 | 5.53 |
| REST place_order | 10 | 7.32 | 7.22 | 8.30 |
| REST preview_order | 10 | 5.86 | 5.83 | 6.76 |
| REST search_restaurants | 10 | 13.66 | 8.93 | 32.34 |
| REST track_order | 10 | 3.17 | 2.92 | 5.58 |
| REST view_cart | 10 | 4.96 | 4.83 | 6.00 |

See [client setup](MCP_CLIENT_SETUP.md) for prerequisites, side effects and reproduction. These checks evaluate the protocol and commerce services. Agent evaluations remain pending.
