# Deployment runbook for the authorized release

## Render backend only

Connect the private `main` branch to a Free Docker Web Service named `twiggy-genie-api`. Leave the root and Docker context at repository root, set Dockerfile Path to `./backend/Dockerfile`, Docker Command to `python render_start.py`, and Health Check Path to `/ready`. Select the same region as the fresh Free PostgreSQL 17 service `twiggy-genie-db`. Remove database external IP allowlist entries and use the internal connection URL in `DATABASE_URL`.

Set `ENVIRONMENT=production`, `ORDER_SIMULATION_SPEED=1`, independent `JWT_SECRET` and persistent Fernet `GENIE_APPROVAL_KEY` as runtime settings. Set `GROQ_MODEL=openai/gpt-oss-120b` and supply the separately approved key through Render's environment settings. Render provides `PORT` and `RENDER_EXTERNAL_HOSTNAME`. Startup allows that exact hostname and the loopback MCP endpoint. CORS and browser MCP origins default to empty lists for the backend-only release. Once the frontend is deployed, set the API's `CORS_ORIGINS` to its exact HTTPS origin and use the actual API HTTPS origin for the frontend's `NEXT_PUBLIC_API_URL` and `TWIGGY_API_URL`. Set `TWIGGY_WEB_ORIGIN` to the frontend's exact HTTPS origin.

Startup serializes Alembic and catalogue initialization in PostgreSQL before opening the server port. It fetches and validates the official archive only when catalogue counts need initialization or repair. Render can pass environment values to the Docker build, so the Dockerfile does not declare secret arguments or access secrets during build. Confirm the workspace has free instance hours, build minutes and bandwidth before deploying.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.smoke_release \
  --backend "$TWIGGY_RENDER_ORIGIN" --backend-only --confirm-simulated-orders
```

Free web instances have 512 MB and 0.1 CPU and sleep after 15 idle minutes. Background work pauses while asleep. Free PostgreSQL expires after 30 days. Hobby includes 500 pipeline minutes monthly, and the HTTP response cap is 100 minutes. Verify SSE and actual usage on the deployed service. [Free limits](https://render.com/docs/free) · [Build usage](https://render.com/docs/build-pipeline) · [HTTP limit](https://render.com/articles/why-does-my-render-app-time-out-after-30-seconds).

## Railway reference

Keep the repository private. Confirm separate approvals for provisioning, spend, production credentials, catalogue exposure and live inference before each action. Check the authenticated Railway workspace and record the plan, approved maximum cost and hosting duration. [Current preflight](HOSTED_DEPLOYMENT_RESULTS.md) · [Release checklist](RELEASE_CHECKLIST.md).

1. Create a private Railway project with PostgreSQL 17 in the chosen deployment region. Attach persistent storage at the image's PostgreSQL data directory and remove the public TCP proxy. Record the service name and private connection reference. Initialize a **new** database. Do not copy development JWTs, user tables, approval rows or order data.
2. Connect the authorized private GitHub branch to two services. Use one API instance and one frontend instance. Leave autosuspension off. Do not configure multiple workers or replicas.
3. For the API, set Root Directory to `/` and `RAILWAY_DOCKERFILE_PATH=backend/Dockerfile`. Use its image start command. Set API secrets and explicit host/origin lists from [configuration](PRODUCTION_CONFIGURATION.md). Reference the PostgreSQL service's **private** URL in `DATABASE_URL`, for example `${{Postgres.DATABASE_URL}}` when that value resolves privately. Generate the backend and frontend public domains in Railway before setting CORS and MCP host lists. Allow only the required ports and avoid wildcards.
4. Set `RAILWAY_DEPLOYMENT_DRAINING_SECONDS=75` and `RAILWAY_DEPLOYMENT_OVERLAP_SECONDS=0` for the API. Review the [teardown behavior](https://docs.railway.com/deployments/deployment-teardown) before the first redeploy. Set API health check to `/ready` and initial timeout to 120 seconds. Start with a pre-deploy command `sh -ec 'alembic upgrade head && python -m scripts.bootstrap_catalogue --download-official'` only after confirming organizer permission to use the catalogue on a public service. Subsequent migrations can run `alembic upgrade head` alone. The bootstrap fetches a fixed organizer URL with a bounded size, checks SHA-256, compares the reviewed audit and verifies imported rows. It creates no accounts. If the organizer link is unavailable, transfer an approved checksum-matching archive over an authorized private mechanism and run `python -m scripts.bootstrap_catalogue --archive /private/path/twiggy.zip` in a release maintenance job that can reach the private database. Do not add raw data to Git or the image.
5. For the frontend, set Root Directory to `/apps/web`. Use its detected Dockerfile and image start command. Set build argument `NEXT_PUBLIC_API_URL` to the generated backend domain with HTTPS. Set `TWIGGY_API_URL` to the same trusted backend origin, and `TWIGGY_WEB_ORIGIN` to the exact frontend HTTPS origin. Set its health check to `/`. Keep Groq, JWT, approval and DB secrets off this service.
6. Once the actual domains are authorized and deployed, verify certificates and API `/ready`. Use the following runner only against your own release. It creates evaluation users and simulated orders. It tests the exact MCP URL, account provisioning, all mandatory tools, policy denials, isolated ownership, both browser approval steps and SSE resume. Test the developer page and mobile UI with an independent browser pass. Verify provider costs and quota before enabling live inference publicly.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.smoke_release \
  --backend https://YOUR-BACKEND \
  --frontend https://YOUR-FRONTEND \
  --confirm-simulated-orders
```

7. Configure private backups, a restore exercise and platform limits. Test an approval across a deliberate redeploy, check time to first SSE event and replay, test session expiry, and record actual hosted behavior. Initial evaluation uses 1×. An accelerated demonstration must run separately and leaves existing effective deadlines unchanged.

## Rollback

For app-only changes, redeploy the last known compatible image after verifying schema compatibility and preserving the keys. The readiness endpoint requires an exact expected Alembic revision, so an older image can refuse a newer schema. Plan a forward repair by default. A destructive schema rollback or restore needs a separately approved maintenance window and a tested backup. See [backup procedure](BACKUP_AND_RECOVERY.md).
