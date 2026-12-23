# Private release checklist

Phase 16A is local. A private push, remote CI trigger, cloud provisioning, spend, production credential generation, external deployment test and any public visibility change each require appropriate authorization. The organizer archive remains outside Git.

## Before an authorized private push

- Confirm the exact private repository, owner and branch. Independently confirm public visibility was not enabled.
- Review the official dataset permissions, screenshot privacy, redacted report contents and full-history Gitleaks results.
- Keep the existing branch and local commits. If the remote has moved, review the divergence first.
- After approval, run these exact commands from the workspace.

```sh
git status -sb
git remote -v
git fetch origin main
git rev-list --left-right --count origin/main...main
gitleaks git --redact=100 --log-opts=--all .
git push origin main
```

Stop before pushing if the remote-only count is nonzero or any scan fails. Check the **new commit's** GitHub Actions run. Historical green runs do not verify the Phase 16A workflow.

## Before an authorized cloud release

Track the separate approvals and actual verification state in the [hosted release report](HOSTED_DEPLOYMENT_RESULTS.md). Get a spending maximum and hosting duration before provisioning. Review shared workspace workloads before setting an authorized compute alert or hard limit.

- Approve the platform, expected plan usage and spending cap. Confirm Groq plan and funded quotas before setting the inference key.
- Verify organizer permission for catalogue hosting. Confirm the release image and migration SHA.
- Create independent production variables and a fresh PostgreSQL 17 volume with no TCP proxy.
- Configure exact domains and origin/host lists. Check production readiness and developer docs.
- Verify external MCP negotiation, safe checkout, independent high-value approval, logout, SSE resume, clock isolation and a restart from actual hosted URLs.
- Test a backup restore and confirm recovery clocks and notification ownership.
- Confirm remaining case 5 organizer ambiguity. Keep the saved cap binding. Run a separately authorized focused model check for case 36 when provider quota and spend conditions allow.
- Gate any public demo on actual safety checks and measured infrastructure behavior.
