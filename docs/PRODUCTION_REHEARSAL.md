# Isolated production rehearsal results

Both release images and a fresh PostgreSQL 17 volume ran in project `twiggy-rehearsal`. A read-only digest comparison confirmed all 188 development orders from the Phase 13 checkpoint remained. A local Caddy service terminated TLS at `https://localhost:3443` for Next and `https://localhost:3444` for FastAPI. Only the loopback host could reach these ports. The API ran in production mode on a non-default assigned container port. No Groq credential was supplied to the rehearsal. The existing development volume was never mounted into the rehearsal project.

| Check | Result |
|---|---|
| Clean migration and seed | Empty users, orders, approvals and restaurants after Alembic upgrade. Repeated imports verified 120 restaurants, 3,000 dishes, 7 canonical allergens and 3,133 allergen links. Alembic head `b61a7c34f205` and no drift. |
| HTTPS smoke | 30 assertions passed, including evaluation token, authenticated MCP and all eight mandatory functions. Both MCP protocol eras (2026-07-28 and 2025-11-25) independently listed 16 tools over TLS. Additional checks covered policy denials, tracking, cancel, Secure HttpOnly session, opt-in, SSE replay and trusted approval. |
| High-value recovery | First approval created a separate child and no order. The child survived a real API container restart. A second authenticated approval created exactly one order. |
| Mobile and desktop | Two real Playwright TLS checks passed, including ordinary approvals, live progression, interrupted stream recovery, personalized suggestions, spend-limit enforcement, reorder approval and configured developer URL. |
| Boundary checks | An untrusted MCP Host returned 421, untrusted MCP Origin returned 403, and production OpenAPI returned 404. Development slash commands returned 422. |
| Backup and restore | Restored into another empty rehearsal database. The revision and counts matched for 8 orders, 8 lines, 8 approvals and all catalogue rows at dump time. |
| Other regressions | 527 Python tests and 676 generated examples passed. Main browser suite passed 26 with two opt-in preference fixtures skipped in that run. Inspector-enabled network run passed two tests. Ruff, dependency checks, TypeScript, ESLint and production build passed. |

Initial release-browser test selection matched more than one menu variant. The fixture now selects the exact dish name and waits for the add response. Both viewports passed with that corrected selector. The simulator ran at 1× for direct MCP and secure-session smoke. The separate browser route used 1800× for new simulated purchases to exercise delivered-history learning. The rehearsal returned to 1×. There was no exposed test clock.

## Local measurements

Measured on Docker Desktop, ARM64. Image size is Docker's reported byte count, converted to decimal MB. CPU is a single instantaneous container snapshot during a small burst and memory includes the runtime and dependencies. The burst used four authenticated readers and 80 catalogue searches through the local TLS proxy. These figures are not estimates of maximum capacity.

| Service | Image MB | Idle memory | Burst memory | Burst CPU |
|---|---:|---:|---:|---:|
| API | 93.2 | 134.7 MiB | 138.9 MiB | 40.71% |
| Next.js | 207.2 | 69.53 MiB | 69.53 MiB | 0.00% |
| PostgreSQL | 115.0 | 51.89 MiB | 59.48 MiB | 5.17% |

The API and frontend were verified ready via HTTPS 5.46 seconds after starting container recreation, including polling and orchestration overhead. Median search latency was 14.55 ms. Four PostgreSQL client connections were observed, excluding the measurement connection. The frontend was running but was outside the search burst path. The previous official Phase 13 evaluation measured 2.223 seconds per provider request and 2.209 seconds per scenario excluding pacing. No new provider latency was measured. [Sanitized rehearsal evidence](../evals/results/rehearsal16a.json).

## Reproduce from a fresh local project

Generate throwaway **local rehearsal** values and keep the file out of Git. Run only on a machine with free loopback ports 18000, 3443 and 3444. The smoke and browser tests create simulated accounts and purchases. Use official R001 hours for the known menu fixture.

```sh
umask 077
REHEARSAL_ENV_FILE=$(mktemp)
backend/.venv/bin/python - "$REHEARSAL_ENV_FILE" <<'PY'
import secrets, sys
from pathlib import Path
from cryptography.fernet import Fernet
Path(sys.argv[1]).write_text(
    "REHEARSAL_DB_PASSWORD=" + secrets.token_hex(32) + "\n"
    "REHEARSAL_JWT_SECRET=" + secrets.token_hex(48) + "\n"
    "REHEARSAL_APPROVAL_KEY=" + Fernet.generate_key().decode() + "\n"
)
PY
rehearsal_compose() {
  docker compose --env-file "$REHEARSAL_ENV_FILE" -f deploy/compose.rehearsal.yml "$@"
}
rehearsal_compose build
rehearsal_compose up -d --wait db
rehearsal_compose run --rm --no-deps api alembic upgrade head
rehearsal_compose run --rm --no-deps api python -m scripts.bootstrap_catalogue --archive /input/twiggy.zip
rehearsal_compose run --rm --no-deps api python -m scripts.bootstrap_catalogue --archive /input/twiggy.zip
rehearsal_compose up -d --wait
REHEARSAL_CA=$(mktemp)
rehearsal_compose exec -T tls cat /data/caddy/pki/authorities/local/root.crt > "$REHEARSAL_CA"
PYTHONPATH=backend backend/.venv/bin/python -m scripts.smoke_release \
  --backend https://localhost:3444 --frontend https://localhost:3443 \
  --local-ca "$REHEARSAL_CA" --rehearsal-env "$REHEARSAL_ENV_FILE" \
  --confirm-simulated-orders
REHEARSAL_SPEED=1800 rehearsal_compose up -d --no-deps --force-recreate --wait api
(cd apps/web && npm test -- --config playwright.rehearsal.config.ts --workers=2)
REHEARSAL_SPEED=1 rehearsal_compose up -d --no-deps --force-recreate --wait api
```

For a later clean experiment, use a separate Compose project name and matching port assignments or remove only an explicitly approved disposable project. Preserve the development volume. No cloud services, public endpoints, subscriptions or GitHub writes were created.
