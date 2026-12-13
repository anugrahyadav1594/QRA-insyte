# Final backend audit follow-up

| Audit finding | Resolution |
| --- | --- |
| Connectivity could mask an outdated schema | Separate readiness probe checks the deployed Alembic revision. |
| API connection owned the private schema and bypassed RLS | Separate administrative settings and a dedicated runtime grant script are available. Switching the development login requires administrator approval. |
| Direct SQL could add rewards for incomplete attempts | Revision `0007` requires an eligible evaluated attempt and completion with a receipt in the same transaction. Codex also requires the passing score and all critical flags. |
| Direct SQL could modify invalidated answers | Revision `0007` freezes invalidated and completed assessment history. |
| Invalidation retries could serialize the same timestamp differently after a reload | Both responses now serialize the timestamp in UTC. The behavior was reproduced with a non-UTC PostgreSQL session. |
| Signing-key rotation and revocation lacked a runbook | Standby rotation, refresh behavior, and emergency revocation are documented. Deployment operators still need to validate the runbook. |
| Hosted TLS did not verify peer identity | Explicit CA and hostname verification are configurable. Production certificate validation remains pending. |
| Local write limits did not cover unauthenticated or distributed traffic | Shared pre-authentication limits remain a deployment action. |

Verify development's actual revision before rollout. Pending migrations, the API credential cutover, edge rate limits, and production TLS validation remain administrator actions. Content publication and evaluator-owner approvals remain separate rollout requirements. See [Security and deployment](SECURITY_DEPLOYMENT.md).

## Verification

- Isolated PostgreSQL 17.6 passed a fresh migration to `0007` and an upgrade from `0004` that preserved existing records. The full integrated suite passed 428 tests. Sakshi's original analytics suite at `6f25a75` passed 113 tests.
- A separate restricted login completed authentication, tutorial replay, assessment, concurrent reward finalization, Profile, Codex, and final result retrieval. It was denied schema changes, catalog authoring, ledger mutation, and revision updates. The isolated Supabase API role stand-ins had no access to the private schema.
- Read-only Supabase development verification returned revision `0004`. Liveness and connectivity returned HTTP 200. Readiness returned HTTP 503 because the code requires `0007`.
