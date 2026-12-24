# Final release checklist

Current local `main`: **`294dcf8`** (Alembic head `c92d4e81f307`, 24 tables).
Current Render/Vercel production: **`8e1ea8e`**.
Feature development is frozen. No public push, production deploy, or Aiven migration is authorized yet.

## 1. Dataset publication decision & sanitization plan

Dataset redistribution permission for the official v1 archive (`data/raw/twiggy.zip`, SHA-256 `c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f`) has **not** been established. The raw archive is already excluded from Git, but the **40 organizer evaluation expectation objects (`expected_by_intent`)** are currently embedded verbatim in two tracked files:

- `data/processed/dataset_summary.json` (line 149, key `"expected_by_intent"`)
- `docs/DATASET_REPORT.md` (line 279, section `## Expected by intent`)

### Every dependency on `data/processed/dataset_summary.json`

| File | Usage | Impact if `expected_by_intent` is removed |
|---|---|---|
| `.dockerignore:18` | `!data/processed/dataset_summary.json` | Still required by Docker build context |
| `backend/Dockerfile:11` | `COPY data/processed/dataset_summary.json ./data/processed/` | Still required by container image |
| `scripts/seed_database.py:20` | Compares every key returned by `analyze(path)` against `baseline` (`changed = [key for key in audit if audit[key] != baseline.get(key)]`) plus checks archive SHA-256 | **Will raise `ValueError`** unless `expected_by_intent` is also omitted from the comparison in `seed_database.py` (or kept only in an ignored local file) |
| `evals/direct.py:78` | Reads **only** `["suspicious_text"]` to verify catalogue descriptions are excluded | Unaffected if `suspicious_text` stays |
| `scripts/inspect_dataset.py:159,168,206` | Writes `expected_by_intent` to both `dataset_summary.json` and `docs/DATASET_REPORT.md` | Needs an opt-in flag (e.g., `--include-expectations`, default off for tracked output) or write expectations to an ignored `data/processed/local_expectations.json` |

### Minimal sanitization approach (when authorized; do **not** rewrite Git history)

1. Confirm written organizer permission regarding publishing dataset-derived metadata and evaluation expectations.
2. If expectations must be excluded from the public repo:
   - Update `scripts/inspect_dataset.py` to keep `expected_by_intent` out of tracked `data/processed/dataset_summary.json` and `docs/DATASET_REPORT.md` (emitting only aggregate `expectation_counts` and `distinct_intent_texts`, or writing detailed expectations to an ignored local path from the authorized local `twiggy.zip`).
   - Update `scripts/seed_database.py` line 21 to skip `expected_by_intent` (or verify against `audit` without expectations) while continuing to enforce the exact archive SHA-256, `records`, `issue_counts`, `restaurants`, `dishes`, `csv`, and `suspicious_text` checks.
   - Regenerate both outputs together from the authorized local `twiggy.zip` and review the diff.
   - Re-run `pytest -q` and `docker compose build api` to verify seeding and `evals/direct.py` remain green.
3. Also decide whether to remove or archive the two untracked local files (`evals/results/phase17_hosted_preflight.json`, `evals/results/phase20_aiven_migration.json`).

## 2. Security & full-history scan

- [ ] Confirm target repository owner, branch (`main`), and visibility status before pushing.
- [ ] Run full-history Gitleaks scan and halt if any finding appears:
  ```sh
  gitleaks git --redact=100 --log-opts=--all .
  ```
- [ ] Re-verify no `.env`, `.zip`, `.pem`, `.key`, or private tokens exist in `git ls-files`.
- [ ] Confirm `GROQ_API_KEY`, `JWT_SECRET`, `GENIE_APPROVAL_KEY`, and `DATABASE_URL` are configured strictly in Render environment settings (never in Vercel client env or Git).

## 3. Encrypted Render PostgreSQL backup (before deploy)

- [ ] Create an encrypted backup/dump of the active Render PostgreSQL 17 database (`twiggy-genie-db`) into approved encrypted storage.
- [ ] Verify backup readability/size and record its restore point and UTC timestamp.
- [ ] Confirm current Render PostgreSQL free-tier expiry window (`2027-01-22T08:26:54Z` noted in local preflight) covers the judging period.

## 4. Manual Render backend deploy & additive Alembic migration

- [ ] Verify `render.yaml` settings: `ENVIRONMENT=production`, `ORDER_SIMULATION_SPEED=1`, `GROQ_MODEL=openai/gpt-oss-120b`, `CORS_ORIGINS=["https://twiggy-genie-ochre-seven.vercel.app"]`, `healthCheckPath: /ready`, `autoDeployTrigger: "off"`.
- [ ] Push authorized `main` (`294dcf8` or sanitized follow-up) and trigger a **manual** Render deploy.
- [ ] Confirm startup logs show `render_database_ready` with Alembic revision `c92d4e81f307` and counts `(120, 3000, 7, 3133)`.
  - Migration `c92d4e81f307` is strictly **additive** (creates `group_orders`, `group_participants`, `group_items`, `group_approvals`; modifies zero existing tables or rows).
- [ ] Confirm `GET https://twiggy-genie-api-6mtk.onrender.com/ready` returns HTTP `200` `{"status":"ready"}`.

## 5. Matching Vercel frontend deployment

- [ ] Confirm Vercel env vars: `TWIGGY_API_URL=https://twiggy-genie-api-6mtk.onrender.com` and `TWIGGY_WEB_ORIGIN=https://twiggy-genie-ochre-seven.vercel.app` (no secrets exposed to browser).
- [ ] Deploy matching commit to Vercel and verify `/`, `/genie`, `/explore`, `/groups`, `/orders`, `/settings`, and `/developers` load cleanly with zero console errors.

## 6. Weather feature flag & attribution

- [ ] Keep `WEATHER_RECOMMENDATIONS_ENABLED=false` unless live weather ranking is intentionally enabled for a noncommercial demo.
- [ ] If enabled, verify Open-Meteo attribution (`CC BY 4.0`, noncommercial free API) remains visible in docs/credits.

## 7. Hosted verification (after deploy)

- [ ] **MCP endpoint**: Verify `POST https://twiggy-genie-api-6mtk.onrender.com/mcp` rejects unauthenticated requests (`401`) and lists all 16 tools with a fresh evaluation Bearer token.
- [ ] **Single-user checkout & high-value approval**: Verify preview, rejection, independent approval (`≤ ₹2,000`), and two-step approval (`> ₹2,000`) via browser UI (never exposing raw `confirmation_id`).
- [ ] **Group ordering**: Verify host creation, fragment invite link, second-account join, ownership `403`, privacy (no other member's diet/allergens returned), `group_cart_locked` / `group_checkout_required` enforcement on alternate checkout paths, and invite revocation.
- [ ] **Voice & Hinglish**: Verify text fallback when Web Speech API is unavailable; note clearly that live hosted multilingual Groq evaluation has not been run unless separately authorized.

## 8. Rollback strategy

1. **Application rollback**: Re-deploy Render and Vercel back to **`8e1ea8e`** manually. Because `c92d4e81f307` is strictly additive, `8e1ea8e` does not touch the four `group_*` tables — wait: `8e1ea8e`'s `/ready` dynamically checks `alembic_version == expected_revision()` (`b61a7c34f205`), so rolling Render back to `8e1ea8e` also requires downgrading the migration with `alembic downgrade b61a7c34f205` (only if no group-order audit data needs retention; otherwise restore the pre-deploy encrypted backup).
2. **Database restore**: If corruption occurs, restore the encrypted pre-deploy Render PostgreSQL backup to a fresh database instance and repoint `DATABASE_URL`.

## 9. Final submission links

- Frontend: https://twiggy-genie-ochre-seven.vercel.app
- Backend API: https://twiggy-genie-api-6mtk.onrender.com
- MCP endpoint: https://twiggy-genie-api-6mtk.onrender.com/mcp
- Public GitHub repository: *pending authorization & dataset redistribution clearance*
