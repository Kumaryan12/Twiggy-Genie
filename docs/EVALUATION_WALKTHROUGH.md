# Evaluation walkthrough

1. **Where do the scenarios come from?** The loader reads the original `intents.json` member after checking the v1 archive digest. It preserves all 40 IDs in order, including the 13 distinct text groups and their different profiles.
2. **Which paths run for official cases?** The public evaluation token API provides a synthetic identity. Each intent goes through the Genie API, LangGraph and authenticated MCP. The model is called where a proposal is needed. Six clarification cases resolved before inference.
3. **How is state isolation enforced?** The runner refuses a non-loopback database or a database other than `twiggy_test`. It creates a named disposable schema and provisions a fresh passwordless identity per case.
4. **How does the evaluator fix operating hours?** The lab configures a private reference clock for MCP and approval handling. The original availability flags remain binding.
5. **Can the model see expected outputs?** No. The driver passes the source message and later authorized user turns. Expected dish IDs and assertion sets live in the scorer.
6. **Can Genie approve its own recommendation?** No. The purchase driver inspects the displayed preview and the authenticated cart, then makes a separate request to the pending approval resource.
7. **What proves the order matches the approval?** The scorer matches the cart owner, total, quantity, finalized approval kinds and consumed confirmation to the persistent receipt.
8. **How is a false refusal detected?** The evaluator computes a candidate set independently and checks the structured search total. A no-match string with no executed search fails.
9. **How is strict pricing handled?** “Under” means an exclusive upper bound. The application uses whole-INR thresholds in discovery, and the evaluator checks paid amounts in paise.
10. **Why did case 5 fail safely?** The supplied ₹400 saved cap cannot authorize an order above ₹2,000. The driver did not change that profile budget.
11. **What caused the four early provider failures?** Controlled probes recorded HTTP 400 `tool_use_failed`. Null arguments for integer fields were identified, including in the single-tool comparison and follow-up no-match diagnostics.
12. **How was the change validated?** Both providers passed the affected discovery cases after schema and prompt changes. Case 15 exposed a remaining instance. A focused live rerun passed and a controlled wire test exercised bounded replanning following an already-completed addition.
13. **Why did the official run use 120B?** Both models passed 8/8. 120B had no retries and lower measured elapsed time excluding pacing in this sample. It cost more.
14. **What did the model see during injection checks?** It saw both synthetic name fixtures. The eight official suspicious descriptions were excluded before model context. Their exclusion was verified separately over MCP.
15. **What happens when a run stops?** Each provider attempt reserves quota and is checkpointed. Resume preserves attempted cases, allocates fresh identities and proceeds only with untouched work within the saved limits.
16. **What counts toward M6?** Forty end-to-end official scenarios were attempted. Thirty-four sent model requests. Scripted, deterministic regression, live holdout and direct MCP checks are reported separately.
17. **What should Phase 13 build on?** Evaluate explicit, revocable preference memory on held-out multi-turn cases. Distinguish learned ranking preferences from locked dietary, allergen and budget policy. Measure opt-out, deletion, cross-account isolation and recovery before expanding feature scope.

See [commands and run evidence](EVALUATION_RESULTS.md) and [scoring details](EVALUATION_METHODOLOGY.md).
