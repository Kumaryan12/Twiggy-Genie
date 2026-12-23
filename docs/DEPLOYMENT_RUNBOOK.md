# Deployment runbook for the authorized release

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
