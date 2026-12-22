# Phase 16A deployment architecture

Use one persistent Railway FastAPI instance, one persistent Railway Node.js frontend and one private PostgreSQL 17 service in the same project and region. FastAPI uses one Uvicorn worker. The frontend is the same-origin browser gateway. External judges connect directly to the backend's exact HTTPS `/mcp` path using a bearer from `POST /api/eval/token`. The public network endpoint requires authentication for MCP. The provisioning endpoint is intentionally public and rate-limited.

```mermaid
flowchart LR
    B[Browser] -->|HTTPS, HttpOnly session| N[Next.js Node service]
    N -->|HTTPS, bearer and incremental SSE| A[FastAPI, one worker]
    J[Evaluator or MCP host] -->|HTTPS, bearer| A
    A -->|private network| P[(PostgreSQL 17 volume)]
    A -->|HTTPS inference| G[Groq]
    A -->|same process loopback, authenticated MCP| A
```

The API's provider-assigned port becomes the default loopback MCP port. This avoids a public proxy round trip for internal model tool calls. PostgreSQL stays on the private network with a volume. The selected browser gateway may use the backend's public HTTPS origin. That works across networking generations without relying on private IPv4 reachability or an IPv6 FastAPI listener.

Railway detects Dockerfiles in the service root. The API builds at repository root using `backend/Dockerfile`. The frontend builds from `/apps/web`. Railway provides domains, TLS, a `PORT` value and an isolated pre-deploy container with private networking but no mounted service volume. [Dockerfiles](https://docs.railway.com/builds/dockerfiles) · [Pre-deploy](https://docs.railway.com/deployments/pre-deploy-command) · [Public networking](https://docs.railway.com/networking/public-networking) · [Health checks](https://docs.railway.com/deployments/healthchecks).

## Streaming and platform choice

The client reconnects with the last committed sequence. Server streams send a heartbeat around every ten seconds on idle connections, naturally close at roughly 45 seconds and have a 55-second outer deadline. The Next gateway pipes the response body incrementally and has a 70-second request deadline. No-cache and anti-buffering headers accompany the body. Disconnecting a browser does not cancel the durable turn. Process shutdown cancels local tasks and interrupted work fails closed without replaying commerce. The simulator resumes using persisted order deadlines.

Railway documents up to 15 minutes with continued transfers and a five-minute inactivity bound for HTTP requests. The current application windows fit these published limits. Use persistent services with autosuspension off for initial verification. Cold start, sleep and replica replacement can interrupt a turn or delay simulation progression. Verify the actual public edge, proxy buffering, reconnects and deployments during Phase 16B. [Railway network specifications](https://docs.railway.com/networking/public-networking/specs-and-limits).

Vercel Node.js with Fluid compute is a candidate frontend only. Its documented 300-second default includes time spent delivering a stream, within which the 70-second gateway fits. The function still occupies capacity while connected and requires a public backend origin if Railway private networking is unavailable. Keep simulator and turn execution on Railway. Verify SSE cadence, cookies, duration, deployment protection and usage on the actual Vercel plan before considering a switch. [Vercel duration](https://vercel.com/docs/functions/configuring-functions/duration) · [Vercel limits](https://vercel.com/docs/functions/limitations).

## Resource planning

Start with 512 MiB and one allocated vCPU each for FastAPI and Node, and 512 MiB and one allocated vCPU for PostgreSQL with at least 1 GiB persistent storage on a plan that supports it. These are provisioning estimates for an isolated evaluator workload. Watch database connections, RSS, SSE occupancy and provider quotas. For illustration, a combined average 1.0 GB memory, 0.10 vCPU, 1 GB stored and 2 GB egress corresponds to approximately $12.25/month in metered resources under the published rates. Subscription minimums or credits, backups, network usage, and Groq charges depend on the actual approved plan. [Railway pricing](https://docs.railway.com/pricing/plans).

See [measured local evidence](PRODUCTION_REHEARSAL.md) and [authorization gates](RELEASE_CHECKLIST.md). No public edge or cloud account resource was created for this phase.
