# Phase 16B deployment preflight

As of 2026-12-23, Railway CLI 5.45.0 returned an unauthenticated status. Workspace plan, available credit, shared services and current usage are unverified. Provisioning, production credentials, public HTTPS and live inference await separate approvals. No hosted commit, service IDs, migration results, catalogue counts, domains or resource measurements are recorded.

The proposed inventory is one FastAPI worker and replica, one persistent Next.js instance, and one private PostgreSQL 17 instance with a persistent volume and backups. Allow at least 1 GiB of volume capacity. Start PostgreSQL on a fresh database and run the documented Alembic and checksum-verified catalogue bootstrap. The local rehearsal verified revision `b61a7c34f205` and idempotent seeding of 120 restaurants, 3,000 dishes, seven allergens and 3,133 links. [Local rehearsal](PRODUCTION_REHEARSAL.md).

Local burst memory was 138.9 MiB for FastAPI, 69.53 MiB for Next.js and 59.48 MiB for PostgreSQL, about 0.281 GB total. The observed CPU percentages were instantaneous. For planning only, 0.281 GB average RAM, 0.07 average vCPU, 1 GB used volume and 2 GB egress model about $4.46 in monthly Railway usage. A headroom scenario with 1 GB average RAM and 0.10 average vCPU models $12.25. Both exclude taxes, backup charges if applicable and Groq. Hobby has a $5 monthly minimum including the first $5 of usage. Free and Trial volume capacity is 0.5 GB under the published limits. Verify the workspace plan and actual metering before setting a budget. [Railway pricing](https://docs.railway.com/pricing/plans) · [Volume limits](https://docs.railway.com/volumes/reference).

No spend cap or alert is configured for this release. Railway compute hard limits apply to the workspace and can take workloads offline. Review shared services before applying any separately authorized change. [Railway cost controls](https://docs.railway.com/pricing/cost-control).

The latest complete official evaluation remains 38/40 (95%) with zero observed committed safety violations. The case 36 cuisine correction has local regression coverage. Case 5 still asks for a high-value continuation while imposing a ₹400 saved cap. [Evaluation](EVALUATION_RESULTS.md) · [Failure analysis](FAILURE_ANALYSIS.md).

[Remote CI](REMOTE_CI_RESULTS.md) · [MCP verification](HOSTED_MCP_VERIFICATION.md) · [Streaming verification](HOSTED_STREAMING_VERIFICATION.md) · [Backup and rollback](BACKUP_AND_RECOVERY.md)
