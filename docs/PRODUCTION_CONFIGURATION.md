# Production configuration

Set values through service secrets. Use independent production credentials once Phase 16B authorizes them. Keep backup copies of the approval key and JWT signing secret in controlled storage. Leaving the optional Groq key blank preserves discovery, checkout and deterministic Genie interactions while disabling inference.

| Variable | Service | Value or format |
|---|---|---|
| `ENVIRONMENT` | API | `production`. Enforces required production credentials, exact HTTPS CORS origins and explicit MCP hosts. Disables interactive API docs and development slash messages. |
| `PORT` | API and frontend | Provider-assigned numeric port. Local startup defaults to 8000 and 3000 respectively. |
| `DATABASE_URL` | API and maintenance | Private PostgreSQL connection URL. Accepts PostgreSQL URLs and uses the psycopg driver. |
| `JWT_SECRET` | API | Independent random signing secret, at least 32 bytes. `JWT_ISSUER` defaults to `twiggy`, `JWT_AUDIENCE` to `twiggy-api` and `JWT_TTL_MINUTES` to 60. |
| `GENIE_APPROVAL_KEY` | API | Persistent Fernet-formatted key. Keep identical across redeployment of this environment. |
| `GROQ_API_KEY` | API | Existing inference credential after quota and spend authorization. Empty disables provider calls. |
| `GROQ_MODEL` | API | Set `openai/gpt-oss-120b` for the competition benchmark. Code default is `openai/gpt-oss-20b`. `GROQ_FALLBACK_MODEL` is parsed for compatibility and no automatic fallback is implemented. |
| `GENIE_MCP_URL` | API | Omit for the same-service default `http://127.0.0.1:PORT/mcp`. Explicit values require the exact loopback URI or trusted HTTPS with path `/mcp`. |
| `MCP_ALLOWED_HOSTS` | API | JSON list of exact MCP host authorities, including any explicit port. Include the external backend hostname and `127.0.0.1:PORT`. No wildcard production hosts. |
| `MCP_ALLOWED_ORIGINS` | API | JSON array of exact HTTPS origins permitted for browser MCP. Use `[]` unless a specific browser client requires access. Host checks and bearer remain mandatory. |
| `CORS_ORIGINS` | API | JSON list of exact HTTPS frontend origin(s). No paths or wildcards. |
| `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` | API | Defaults 5 and 5, maximum ten concurrent pool connections at default with five-second checkout and connection timeouts. |
| `GENIE_MAX_TOOL_CALLS`, `GENIE_MAX_MODEL_CALLS`, `GENIE_MAX_TURN_SECONDS`, `GENIE_MAX_HISTORY_TOKENS` | API | Defaults 12, 8, 60 and 12000. The app enforces schema ranges. The last value bounds serialized context bytes in the current implementation. |
| `ORDER_SIMULATOR_ENABLED`, `ORDER_SIMULATION_SPEED`, `ORDER_SIMULATOR_POLL_SECONDS`, `ORDER_SIMULATOR_BATCH_SIZE` | API | Use `true`, `1`, `1` and `50`. The application code default for speed is 60×. Speed changes apply to new orders. |
| `CONFIRMATION_TTL_SECONDS` | API | Default 300 seconds. High-value continuation inherits the original deadline. |
| `EARTH_RADIUS_KM`, `DELIVERY_SPEED_KMH`, `ROAD_DISTANCE_MULTIPLIER` | API | Defaults 6371, 20 and 1.3. Keep these for comparison with the benchmark. |
| `TWIGGY_API_URL` | Frontend runtime | Trusted backend origin without a path or trailing slash. Railway plan uses public backend HTTPS. A private HTTP URL serves the isolated local network only. |
| `TWIGGY_WEB_ORIGIN` | Frontend runtime | Exact public HTTPS frontend origin, no path. Used for Origin checks and Secure cookies. |
| `NEXT_PUBLIC_API_URL` | Frontend **build argument** | Exact public HTTPS backend origin. Intentionally public and embedded at build time. It drives landing health and the developer page. Rebuild when it changes. |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | PostgreSQL / local Compose | Image bootstrap credentials. Use the provider's SQL service variables for Railway. Never pass them to the browser. |

There is no separate session encryption or signing secret in Next. The gateway stores the API-signed JWT in a Secure, HttpOnly, SameSite=Strict cookie and checks a session fingerprint. It forwards the bearer over server-side preconfigured URLs. The frontend receives no database, Groq or approval keys.

For each hosted release, record variable names, owning services and validation outcomes. Verify the approval key persists across an authorized redeploy. Keep key values out of deployment reports and use the hosted preflight to track approval for credential creation and Groq reuse. [Hosted deployment status](HOSTED_DEPLOYMENT_RESULTS.md).

Rate windows use constants of 20 sign-ups, 30 logins and 180 evaluation tokens per minute per directly observed peer. Forwarded peer claims are deliberately ignored. Behind a proxy the peer may be shared. SSE admits 6 active streams per owner and 96 per process. Synchronous and background turns share 8 process-local slots. These bounds are application constants with no environment knobs.

`TEST_DATABASE_URL` is used only by local and CI database tests. `REHEARSAL_*` in the Compose file are local ephemeral inputs. `TWIGGY_E2E`, `TWIGGY_STREAM`, `TWIGGY_FAST`, `TWIGGY_CAPTURE`, `TWIGGY_GROQ`, `TWIGGY_PREFERENCES` and `GENIE_VERIFY_INSPECTOR` are test or audit switches. The deployment image does not carry test fixtures, test servers, fixed-clock injection or local credentials.
