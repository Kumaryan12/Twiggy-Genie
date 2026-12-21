# Twiggy Genie

Twiggy Genie will let a web assistant and external AI clients use the same food ordering tools. Phase 2 includes a responsive Next.js preview, FastAPI authentication and profiles, PostgreSQL catalogue ingestion and evaluation identities. This is simulated commerce with no real payment or ordering service. The status indicator checks the API once on page load.

## Local setup

Use Python 3.12, Node 24 or 26 and npm. Local checks used Python 3.12.14, Node 26.0.0 and npm 11.12.1. CI uses Node 24. Run commands from the repository root in a POSIX shell.

```sh
python3.12 scripts/init_env.py  # once on a fresh clone with no .env
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
(cd apps/web && npm ci)
```

The generator writes random local credentials to an ignored .env and refuses to overwrite it. The API reads that file. Existing installations should reconcile new keys with .env.example before starting. Keep the password consistent with the persistent volume. For a different API address set NEXT_PUBLIC_API_URL in apps/web/.env.local before starting or building Next.js. Only that public URL belongs in browser configuration. Set CORS_ORIGINS in root .env to a JSON array of exact web origins.

## Database and API

Install Docker Compose and start Docker. On a fresh clone, first download the official ZIP using **Reproduce the audit** below. Run these commands from the root. The migration and seed run on the host.

```sh
docker compose --profile test up -d --wait db test-db
(cd backend && .venv/bin/alembic upgrade head && .venv/bin/alembic current && .venv/bin/alembic check)
PYTHONPATH=backend backend/.venv/bin/python -m scripts.seed_database
```

The seed is safe to repeat. See [database operations and ER diagram](docs/DATABASE.md) for schema details and isolated migration rollback tests.

## Run

In the first terminal run the API.

```sh
(cd backend && .venv/bin/uvicorn app.main:app --reload --no-access-log)
```

Alternatively run `docker compose up --build api`. In a second terminal run the following and open http://localhost:3000.

```sh
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/api/v1/health
(cd apps/web && npm run dev)
```

## Reproduce the audit

Reuse an existing archive. On a fresh clone download once and verify the observed v1 digest before inspecting. A mismatch requires source review. No raw files are tracked.

```sh
mkdir -p data/raw
if [ ! -e data/raw/twiggy.zip ]; then
  curl -fLsS --max-filesize 4000000 https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip -o data/raw/twiggy.zip.part &&
  mv -n data/raw/twiggy.zip.part data/raw/twiggy.zip
fi
echo 'c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f  data/raw/twiggy.zip' | shasum -a 256 -c - &&
python3.12 scripts/inspect_dataset.py
```

The script reads only six exact member paths into memory and caps both archive and expanded size at 4 MB. It regenerates the [report](docs/DATASET_REPORT.md), [dictionary](docs/DATA_DICTIONARY.md) and [JSON summary](data/processed/dataset_summary.json). The digest identifies this download and is not a publisher signature.

## Checks

Stop next dev before running the production build. Browser checks start a production server on port 3210 and stub only the health response. CI starts isolated PostgreSQL, downloads the official archive, verifies SHA-256 and runs all tests including synthetic invalid archives. Missing or changed input fails the job.

```sh
backend/.venv/bin/python -m pip check
backend/.venv/bin/python -m pytest -q
(cd apps/web && npm run lint && npm run typecheck && npm run build && npx playwright install chromium --only-shell && npm test)
docker compose --profile test config --quiet
```

## Competition token

POST /api/eval/token requires no prior authentication. Each successful call returns HTTP 200 with only `{"token":"..."}` for a fresh user. Use the same bearer scheme as regular login. Budget is a positive integer in rupees. Diet accepts veg, jain, eggetarian or nonveg.

```sh
api=http://127.0.0.1:8000/api
token=$(curl -fsS "$api/eval/token" --json '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}' |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
curl -fsS "$api/auth/me" -H "Authorization: Bearer $token"
curl -fsS "$api/profile" -H "Authorization: Bearer $token"
unset token
```

[Authentication examples](docs/AUTHENTICATION.md) cover signup, login, profile changes, validation and JWT handling. Default access lifetime is 60 minutes. See http://127.0.0.1:8000/docs for request schemas.

## Limitations and submission

Health checks liveness only. The preview cannot take orders. No MCP, LLM, simulator or deployed service exists yet. The injection scan is heuristic. Empty allergen lists give no guarantee of safety. See [architecture](ARCHITECTURE.md) for future work. The competition requires a **public GitHub repository before submission**. A separate authorized visibility change is pending.
