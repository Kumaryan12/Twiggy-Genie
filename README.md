# Twiggy Genie

Twiggy Genie will let a web assistant and external AI clients use the same food ordering tools. Phase 1 includes a responsive Next.js preview, two FastAPI liveness routes and an offline audit of the official dataset. The status indicator checks the API once on page load.

## Local setup

Use Python 3.12, Node 24 or 26 and npm. Local checks used Python 3.12.14, Node 26.0.0 and npm 11.12.1. CI uses Node 24. Run commands from the repository root in a POSIX shell.

```sh
cp -n .env.example .env
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
(cd apps/web && npm ci)
```

The API reads root .env. Defaults work without secrets. For a different API address set NEXT_PUBLIC_API_URL in apps/web/.env.local before starting or building Next.js. Only that public URL belongs in browser configuration. Set CORS_ORIGINS in root .env to a JSON array of exact web origins.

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

Stop next dev before running the production build. Browser checks start a production server on port 3210 and stub only the health response. CI uses synthetic invalid archives without downloading the official data.

```sh
backend/.venv/bin/python -m pip check
backend/.venv/bin/python -m pytest -q
(cd apps/web && npm run lint && npm run typecheck && npm run build && npx playwright install chromium --only-shell && npm test)
docker compose config
```

## Limitations

Health checks liveness only. The preview cannot take orders. No database, authentication, MCP, LLM, simulator or deployed service exists yet. The injection scan is heuristic. Empty allergen lists give no guarantee of safety. See [architecture](ARCHITECTURE.md) for the future competition contract.
