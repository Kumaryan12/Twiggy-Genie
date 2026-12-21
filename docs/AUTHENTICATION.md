# Authentication and profiles

This is simulated commerce. Evaluation identities have no administrative rights. Keep provisioning available to competition judges. A fresh UUID and internal email are generated on every valid request. Its password hash is null and login is prohibited. No delivery location is inferred from a city.

| Route | Request | Success |
|---|---|---|
| POST /api/auth/signup | Evaluation fields plus email and password, optional profile details | 201 token |
| POST /api/auth/login | Email and password | 200 token |
| POST /api/eval/token | Exactly diet, allergens, city, budget | 200 token |
| GET /api/auth/me | Bearer | ID, email (null for evaluation), account type |
| GET /api/profile | Bearer | Own profile |
| PATCH /api/profile | Bearer and partial profile | Updated profile |

The API accepts whole rupees from 1 to 21,474,836. Diet is veg, jain, eggetarian or nonveg. City matches the seeded catalogue case-insensitively. Allergens use dairy, gluten, soy, peanut, tree_nut, egg and shellfish. Peanuts, eggs and tree nuts normalize to canonical tags. Unknown values fail explicitly. PATCH replaces the list when supplied. An empty list clears it. Optional full_name, address, latitude and longitude may be cleared with null. Send both coordinates together. Omitted fields stay unchanged.

## Examples

Run in a local shell with the API listening on port 8000. The password is generated for this example. Avoid shell tracing and sharing tokens.

```sh
api=http://127.0.0.1:8000/api
email="demo-$(openssl rand -hex 8)@example.org"
password=$(openssl rand -hex 24)
extract_token() { python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])'; }
token=$(printf '{"email":"%s","password":"%s","city":"Pune","allergens":[],"diet":"veg","budget":500}' "$email" "$password" |
  curl -fsS "$api/auth/signup" --json @- | extract_token)
token=$(printf '{"email":"%s","password":"%s"}' "$email" "$password" |
  curl -fsS "$api/auth/login" --json @- | extract_token)
curl -fsS "$api/auth/me" -H "Authorization: Bearer $token"
curl -fsS "$api/profile" -H "Authorization: Bearer $token"
curl -fsS -X PATCH "$api/profile" -H "Authorization: Bearer $token" --json '{"allergens":["peanuts"],"diet":"eggetarian","budget":450}'
unset password token
```

## Security boundary

Emails are validated and lowercased. Signup accepts nonblank passwords of 15–128 characters and stores salted Argon2id hashes. Login runs a dummy verification when no password hash is available. Failed login always returns 401 invalid_credentials for well-formed credentials. Duplicate signup returns 409 email_taken. Responses omit hashes. Structured logs record event names and route templates without request bodies or authentication headers.

JWT_SECRET must be independently generated with high entropy and at least 32 bytes. Signing fails closed if absent or too short. HS256 is fixed in code. Tokens require sub, iat, exp, iss, aud and jti. Defaults are issuer twiggy, audience twiggy-api and lifetime 60 minutes. The shared authenticate function validates the token, parses a UUID subject and loads an active user. Protected routes scope database access to that identity. PATCH locks the profile and applies only declared fields in one transaction. Unknown fields are rejected. No refresh tokens or individual revocation list are implemented. Deactivation blocks subsequent access.

Errors use error.status and error.code, with field locations on input failures. Examples include invalid_token (401), unsupported_city, unsupported_allergen and invalid_input (422), rate_limited (429) and signing_unavailable (503). A rolling 60-second per-client window permits 20 signups, 30 logins or 180 evaluation attempts per process. Limits reset on restart. Before internet exposure configure HTTPS, trusted proxy forwarding, shared edge limits, body size limits, secret rotation and evaluation retention. No email verification or password recovery is included.

## Pure policy

Veg accepts vegetarian dishes. Jain additionally requires the Jain flag. Eggetarian permits veg and egg. Nonveg permits all three source types. Independently, conflicting tags always reject. Map unknown dish metadata to None to fail closed for restricted users. An explicit empty list means no allergens listed in this simulation and makes no real-world safety guarantee.

## MCP requests

The same evaluation JWT works at /mcp. EvaluationVerifier implements the SDK TokenVerifier contract and calls authenticate in a worker thread for each request. The ASGI gate issues a plain Bearer challenge on 401. It rejects duplicate credentials. A session ID grants no rights. Browser preflight checks only transport policy. See [MCP security](MCP_SECURITY.md) for isolation and deployment limits.
