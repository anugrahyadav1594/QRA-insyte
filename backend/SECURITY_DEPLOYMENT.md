# Backend security and deployment

## Health and migration compatibility

| Endpoint | Meaning |
| --- | --- |
| `GET /health` | Process liveness. PostgreSQL is outside this check. |
| `GET /health/db` | PostgreSQL accepts a query with the runtime login. |
| `GET /health/ready` | The runtime login can read `public.alembic_version`, and its single revision exactly matches the packaged Alembic head. |

The current head is `0007`. Readiness discovers it from the migration scripts, including in an API-only deployment. Package the full `migrations/` directory with the application. Older, newer, unknown, absent, or multiple revision rows, missing database permissions, and unreachable PostgreSQL all return the same HTTP 503. Configure the load balancer to route learner traffic only to ready instances. The endpoint itself does not gate other routes or validate content availability. An exact match means schema upgrades require a coordinated application cutover.

## Database identities and runtime access

Supply `POSTGRES_*` in the API environment or `backend/.env`. Supply `MIGRATION_POSTGRES_*` in the migration job's environment or an ignored `backend/.env.migrations` using [.env.migrations.example](.env.migrations.example). Each identity has a complete connection configuration and can use a different endpoint. Online Alembic commands require the migration identity. Offline SQL rendering and listing heads require no credentials. Keep the migration secret out of API deployments.

1. An administrator creates a fresh, dedicated login. Use the provider's credential tooling, or `\password` interactively in psql. Use a private secret store for the resulting password. A Supabase session pooler can require a project suffix on the connection username. The role itself and the grants use its unsuffixed name.

   ```sql
   CREATE ROLE insyte_runtime LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION NOINHERIT;
   ```

2. With administrator approval, apply pending migrations as the migration owner. Generate and review the grants with `python -m deployment.runtime_access insyte_runtime` from `backend/`. Apply the output in psql through the approved administrative connection with `ON_ERROR_STOP=1`. Do not supply either database password on the command line.
3. Verify the dedicated login has no inherited grants, schema or table ownership, or other memberships. The script rejects ownership, memberships, privileged role attributes, and persistent creation access on the database, application schema, or revision schema. The login needs `CONNECT` on the database and `USAGE` on the revision schema. Check inherited `PUBLIC` permissions on all other schemas and database `TEMPORARY` before deployment. If a shared platform grants these broadly, have its administrator restrict them where appropriate. The installation script avoids altering instance-wide or shared public-schema ACLs.
4. Deploy the API with only the runtime secret. Rotate any former administrative secret present in an API deployment according to the team's secret rotation process.

| Relations | API runtime access |
| --- | --- |
| `user_profiles` | Read and insert for identity mapping |
| `level_progress`, `replay_sessions` | Read, insert, and update the workflow fields |
| `assessment_attempts`, `attempt_cases` | Read, insert, and update workflow fields. Blueprint and scenario assignment columns have no runtime update grant. |
| `submissions` | Read and insert. Update only evaluation metadata. |
| `xp_transactions`, `codex_unlocks` | Read and append |
| `scenarios`, `scenario_versions` | Read. Trusted catalog publishing uses a separate administrative operation. |
| `public.alembic_version` | Read only |

The grants install operation-specific RLS policies for the runtime login. This is a shared server role, so its policies allow the rows needed by the API across learners. Per-learner authorization comes from verified Supabase identity and ownership-scoped repository queries. Composite foreign keys preserve ownership when records reference one another. A compromised runtime database login can read private learner and scenario data, so keep the login server-only. Existing private-schema restrictions for Supabase `anon`, `authenticated` and `service_role` are preserved.

## Migration 0007 integrity safeguards

XP and Codex inserts lock their source assessment and verify ownership, level, and eligibility. The XP amount still comes from the reward service, and the recorded assessment score must match the evaluated score. Codex requires a passing score of at least 80 and all three critical flags. Deferred triggers require the assessment to be completed with its receipt in the same transaction. Finalization can therefore insert the ledger and unlock before marking the attempt complete. Existing append-only protections remain in place.

Completed and invalidated attempts and their answer and case history are frozen. Child writes lock their parent and cannot race past a terminal transition. Tutorial submissions have no assessment parent and retain their existing workflow. The migration installs write-time guards and preserves historical rows, including records created under older rules. Review historical anomalies before rollout. PostgreSQL owners and administrators can alter or disable controls, so keep those identities outside the API and audit administrative operations.

## JWT signing keys and rate limits

The API checks signed Supabase JWTs with the configured issuer and authenticated audience. The local JWKS set is cached per process for five minutes, with a five-second fetch timeout and no separate per-key cache. An unknown key ID can trigger a refresh after the library's 30-second cooldown. Supabase caches the endpoint at its edge for ten minutes. For normal rotation, publish a standby key, allow both caches to refresh, confirm workers see the standby key, then activate it. Keep the previous key available until tokens issued with it have expired and follow the provider's documented cache windows. [Supabase signing keys](https://supabase.com/docs/guides/auth/signing-keys)

In an emergency, restrict affected traffic at the edge if needed. If the compromised key is active, rotate to a known-good standby key, then revoke the compromised key in Supabase. Coordinate JWKS propagation and restart API workers to clear their local caches. Confirm the retired key is absent from the provider response and tokens signed with it are rejected across workers before restoring traffic. Local signature verification does not check live sessions or sign-out state. Access tokens can remain usable until expiration while their signing key is trusted. [Supabase signing keys](https://supabase.com/docs/guides/auth/signing-keys)

Replay and assessment writes already have per-user process-local limits of 30 and 60 requests per ten seconds respectively. Counts are independent across workers and replicas and reset on restart. The verified-user limit runs after authentication and cannot protect JWT parsing, JWKS lookups, or identity provisioning from unauthenticated traffic. Configure a shared ingress limit before authentication, with trusted proxy IP handling and suitable request, header, and connection limits. Establish rollout thresholds with the team.

## Production PostgreSQL TLS

Use the provider's exact database hostname and mounted trusted CA. Configure `POSTGRES_SSLMODE=verify-full` and `POSTGRES_SSLROOTCERT` for the API. Configure their `MIGRATION_` equivalents for migration jobs. The settings require an existing CA file for verification modes. `verify-full` verifies the certificate chain and hostname. Development may keep its current `require` setting pending rollout. Verify the actual production connection succeeds with the expected CA and fails with an untrusted CA or wrong hostname during deployment validation. [PostgreSQL TLS verification](https://www.postgresql.org/docs/current/libpq-ssl.html)

## Browser access

For separate browser and API origins, set `CORS_ALLOWED_ORIGINS` to a JSON array of exact frontend origins. Use HTTPS outside local loopback development. Enter an origin with its scheme, host and nondefault port, without a path or trailing slash. Wildcards and opaque origins are rejected. The API permits preflights for `GET` and `POST` with `Authorization` and `Content-Type`. Browser cookie credentials are disabled. JWT verification and ownership checks still apply to learner requests. [FastAPI CORS](https://fastapi.tiangolo.com/tutorial/cors/)

For same-origin deployment, leave `CORS_ALLOWED_ORIGINS=[]` and route `/api/v1/*` through the frontend HTTPS proxy to FastAPI. Preserve the Authorization header and avoid caching authenticated responses at the edge. Use a single CORS owner to avoid duplicate response headers. See [Frontend integration](FRONTEND_INTEGRATION.md).

## Rollout and verification

1. Obtain approval for `0005` through `0007`, the restricted database login, and ingress security configuration. Review offline SQL with `python -m alembic upgrade 0004:head --sql`, take a backup, and plan the coordinated cutover. Verify the target revision with the migration credential before changing it.
2. After migration and grant installation, verify `alembic current`, check all three health endpoints with the runtime login, and test sign-in and learner workflows in staging. Confirm schema modification, scenario authoring, ledger updates, and the public Supabase roles are denied.
3. For regression tests, use a disposable loopback PostgreSQL instance. Set its administrative test connection through `POSTGRES_*`, then set `INSYTE_RUN_DB_TESTS=1` and `INSYTE_TEST_RUNTIME_ROLE=1`. Run `python -m pytest`. The tests migrate isolated schemas, provision separate temporary runtime logins, and clean them up. Create isolated `anon`, `authenticated` and `service_role` no-login stand-ins to exercise hosted-role restrictions. Do not use Supabase development for the restricted-role test.
