# Local browser walkthrough

From a seeded installation follow the [launch steps](../README.md) and open http://localhost:3000. Use synthetic inputs only. Each simulated purchase persists. See [actual verification and failures](FRONTEND_TESTING.md) and [screenshots](FRONTEND_ACCESSIBILITY.md).

1. Choose Start ordering and either create a regular account or select Start evaluation. The latter creates a fresh vegetarian Bengaluru shopper with peanut excluded and ₹5,000 saved. A reload restores the session. Signing out of an evaluation account ends access.
2. In Settings confirm the exclusions and set the saved budget to ₹500. Confirm the review dialog. In Explore search for food, inspect filters, reset them and open a menu. Saved restrictions still apply. Closed restaurants show unavailable items when included.
3. During R001 service hours open /restaurants/R001 and choose an eligible ₹343 item. Set its quantity to two. Expect budget rejection and the original single unit. The server controls availability, so use the current menu and fees when reproducing.
4. Choose Review order. Check destination, amounts, diet and restrictions. Reject once. Request a new preview and approve it explicitly. Open Track order for the original purchase and the current simulated timeline.
5. With a separate fresh evaluation account, submit `/add D0001 1` and change the quantity to six. At the observed ₹2,058 total, the first approval yields a new decision. Check the warning, approve again and inspect the timeline. If eligible, confirm cancellation and check the CANCELLED event. When cancellation closes, refresh the latest status. No real funds move.
6. In Genie, start another conversation. With live Groq configured, try “Show me the menu at R001”, “Add D0001” and “Preview my order” as separate messages. Inspect structured steps and the basket after each. Use the independent review buttons. Reload to resume. Browser automation completed this path with live Groq. A future run may differ.
7. For temporary restrictions try “Keep the budget under ₹300”, then “Actually ₹400 is fine”. The second request needs an explicit preference decision and remains capped by the saved profile. To examine external integration open /developers.

## Change map

- Backend files in backend/app include genie/graph.py, genie/store.py and genie_api.py. The matching regression is in backend/tests/test_genie.py. The response extension requires no migration.
- scripts/run_genie_eval.py adds optional pacing. evals/results/genie_openai_gpt-oss-20b.json records the observed run.
- The apps/web/app tree includes layout.tsx, globals.css, page.tsx, status.tsx, bowl.tsx, brand.tsx, account.tsx, workspace.tsx, chat.tsx, catalogue.tsx, orders.tsx, ui.tsx, api.ts, genie/page.tsx, developers/page.tsx, [...path]/page.tsx and api/[...path]/route.ts.
- Build and test changes include apps/web/next.config.ts, package.json, package-lock.json, landing.spec.ts, genie.spec.ts and commerce.spec.ts. The existing landing and approval assertions remain.
- The architecture, design, accessibility, test and walkthrough documents link to role-specific evidence. Run `git diff --name-status 8794bda..HEAD` for the full list.
