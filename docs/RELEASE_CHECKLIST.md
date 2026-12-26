# Final release checklist

## Production release verified on 26 December 2026

| Surface | Live state |
|---|---|
| [Vercel frontend](https://twiggy-genie-ochre-seven.vercel.app/) | `f165f5b84e570df39e999795b2f78053e203556e`, deployment `dpl_38kCghs6x345Yv1g7pxuFsDVAqqd`, READY |
| [Render backend readiness](https://twiggy-genie-api-6mtk.onrender.com/ready) | `1b35b213e714e0736c7ae43a3702013697cd0cb2`, deployment `dep-dcmfr7p42hec73eforhg`, live |
| [MCP Streamable HTTP](https://twiggy-genie-api-6mtk.onrender.com/mcp) | Authenticated endpoint. See the [16-tool reference](MCP_TOOL_REFERENCE.md). |
| [Evaluation token](https://twiggy-genie-api-6mtk.onrender.com/api/eval/token) | `POST /api/eval/token` for a fresh passwordless identity |

- [x] GitHub is private. The release was a normal fast-forward of `main`. Its twenty changed files were under `apps/web`, with the gateway and security contracts intact.
- [x] Vercel built from `main` with its production API URLs and web origin. The protected Preview remained separate.
- [x] Render auto-deploy was off. The existing encrypted database backup matched its stored SHA-256 checksum. The live Render deployment and database were left in place.
- [x] [Branch CI](https://github.com/Kumaryan12/Twiggy-Genie/actions/runs/51901901162) and [main CI](https://github.com/Kumaryan12/Twiggy-Genie/actions/runs/51902956496) passed on the release SHA with **559 Python tests** and **35 Playwright tests**, with two opt-in cases skipped. Type generation, lint, build, migrations, archive integrity, and history secret scan passed.

## Verification scope

- **Recorded local results.** 37/37 seeded integration tests, 144/144 responsive checks, and 24/24 axe scans.
- **Hosted results.** 30/30 read-only smoke checks. Desktop light (1440 px) and mobile dark (390 px) covered the landing page, interactive demo, login and signup forms, protected route sign-in screens, developer MCP endpoint, photography, and Geist and Fraunces fonts. There were zero unexpected console errors. Render health and readiness returned HTTP 200.
- **Hosted gateway.** Signed-out and invalid sessions returned 401, untrusted Origin returned 403, and browser gateway raw order preview and placement returned 404. Direct Render placement returned 401 without authentication.
- **Unverified in this release.** Signed-in Genie, Explore, Groups, Orders, Settings and checkout, evaluation token issuance, browser-native speech recognition, and hosted Groq inference. Weather defaults off and its production enablement was unverified.
- **Historical live evaluation.** Phase 13 passed 38/40 official intents with zero observed committed safety violations. See the [evaluation results](EVALUATION_RESULTS.md). Delivery remains simulated and checkout uses no real payments. Allergen checks rely on the supplied catalogue labels.

## Frontend rollback

The previous working production deployment was `dpl_8z1MFYCSdbmNX4DsYp5Qu92bPint` at `1b35b213e714e0736c7ae43a3702013697cd0cb2`. If rollback is authorized, select it in the Vercel project's **Instant Rollback** menu, or run `vercel rollback dpl_8z1MFYCSdbmNX4DsYp5Qu92bPint` from the linked project. Confirm the public frontend alias and retest landing, sign-in enforcement, and API status. Render and PostgreSQL require no changes for this frontend rollback. [Vercel rollback documentation](https://vercel.com/docs/instant-rollback)

## Submission gates

- [ ] Submit the repository link, live URL, and project summary by **26 December 2026, 11:59 PM IST**. Use the [technical walkthrough](DEMO_GUIDE.md) for the post-submission interview. A demo recording link is pending. [Competition rules](https://acciojob.com/aiopen/rules)
- [ ] Obtain written dataset redistribution clearance and separate publication authorization. The raw archive is excluded and the current reports omit individual expectations. Older commits still contain the 40 organizer expectations. Keep the repository private until that historical exposure risk is resolved.
- [ ] Keep the live application available through **31 January 2027**. The current Render Free PostgreSQL database expires **22 January 2027 at 1:56 PM IST**. An authorized and verified continuity cutover is still required. See the [continuity runbook](NEON_CONTINUITY_RUNBOOK.md).
