# Insyte backend

This is the standalone FastAPI service for Insyte. The Next.js app and its shared packages live in the sibling `frontend/` workspace and continue to use their existing HTTP and mock adapters.

| Path | Purpose |
| --- | --- |
| `app/main.py` | Creates the API, registers routes, and manages the database engine lifecycle. |
| `app/config.py` | Reads PostgreSQL settings from `backend/.env` and environment variables. |
| `app/db.py` | Holds SQLAlchemy's model base, engine setup, and request-scoped sessions. Sessions close at the end of each request. Future write operations will manage their own commits. |
| `app/api/health.py` | Checks API liveness and PostgreSQL connectivity. |
| `migrations/` | Holds Alembic configuration and revisions. The initial revision establishes migration history and leaves the application schema empty. |
| `tests/` | Exercises the health API, failure handling, and OpenAPI without a running database. |

## Local setup

Install Python 3.11 or newer. Run the following from the repository root in PowerShell.

```powershell
cd backend
python -m venv .venv
Copy-Item .env.example .env
Copy-Item .env.migrations.example .env.migrations
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

On macOS or Linux, use `python3 -m venv .venv`, `cp .env.example .env`, and `.venv/bin/python` in place of the PowerShell equivalents.

### Configure PostgreSQL

For a hosted PostgreSQL database, copy the host, port, database name, and login from the provider's connection details into `backend/.env`. Fill in `POSTGRES_PASSWORD` with the database password. For Supabase, use **Connect → Direct connection**, or **Session pooler** if your network is IPv4-only. Use the SQL connection details from the dashboard. [Supabase connection guide](https://supabase.com/docs/guides/database/connecting-to-postgres)

Use `POSTGRES_SSLMODE=verify-full` with the provider's trusted CA in `POSTGRES_SSLROOTCERT` for deployment. Existing hosted development can use `require`. Configure the separately scoped migration connection in `.env.migrations`. [Security and deployment](SECURITY_DEPLOYMENT.md)

For a local PostgreSQL server, use an existing development database or connect with an administrative role in `psql` and create one. Replace `your_local_role` with the login name you want and enter a password when prompted.

```sql
CREATE ROLE your_local_role LOGIN;
\password your_local_role
CREATE DATABASE insyte OWNER your_local_role;
```

For the local database, supply the owner login through `MIGRATION_POSTGRES_*`. After migration, provision a dedicated API login and apply the runtime grants before supplying `POSTGRES_*` to FastAPI. Environment variables take precedence over the ignored local environment files. [Runtime role setup](SECURITY_DEPLOYMENT.md#database-identities-and-runtime-access)

### Run the API

From `backend/`, apply migrations once a database is available, then start the API.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload
```

With the database settings filled in, the Uvicorn command can also run on its own while PostgreSQL is offline.

Run the health checks in [Swagger UI](http://127.0.0.1:8000/docs). The [OpenAPI schema](http://127.0.0.1:8000/openapi.json) is also available.

| Endpoint | Expected result |
| --- | --- |
| `GET /health` | HTTP 200 with `{"status":"ok"}` when the API is running, even if PostgreSQL is offline. |
| `GET /health/db` | HTTP 200 with `{"status":"ok"}` after a real PostgreSQL `SELECT 1`. Returns HTTP 503 with `{"detail":"Database unavailable"}` if the probe fails. |
| `GET /health/ready` | HTTP 200 if the database revision matches the packaged Alembic head. Returns HTTP 503 if connectivity, permissions, or the revision check fail. |

If the database probe fails, check the PostgreSQL service, the configured host and port, and the role's login and database access. Uvicorn logs HTTP requests and the application logs the type of database error on the server.

## Tests and migrations

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m alembic current
```

The basic tests substitute database sessions. For a live database check, use `GET /health/db`. Compare `alembic current` with `alembic heads`, or use `GET /health/ready` to verify compatibility with the running application. Review [the rollout plan](SECURITY_DEPLOYMENT.md#rollout-and-verification) before upgrading a shared database.

Application models and repository operations are in `app/models.py` and
`app/repositories.py`. See [the storage design](STORAGE.md) for table relationships,
database guarantees, future service responsibilities, and isolated PostgreSQL tests.

To run all tests against a temporary isolated schema, set
`$env:INSYTE_RUN_DB_TESTS = '1'` before running pytest. The default test run skips
database integration tests. Migration downgrade is blocked to protect stored data.

See [AUTH.md](AUTH.md) for Supabase configuration, the protected
`GET /api/v1/auth/me` endpoint, ownership dependencies and standalone Swagger testing.

Level 1 progression is available through protected GET
`/api/v1/level1/progression` and POST `/api/v1/level1/tutorial/start`.
See [PROGRESSION.md](PROGRESSION.md) for state transitions, trusted internal
completion, transaction rules and independent Swagger checks.

See [SCENARIO_CATALOG.md](SCENARIO_CATALOG.md) for the internal historical scenario
catalog, local JSON ingestion, approval and safe integration with future services.

See [TUTORIAL_REPLAY.md](TUTORIAL_REPLAY.md) for the protected Level 1 replay routes,
authored content format, evaluator contract and isolated verification commands.

See [ASSESSMENT.md](ASSESSMENT.md) for the Level 1 assessment routes, evaluator
provenance, blueprint validation, migration and isolated integration tests.

See [REWARDS.md](REWARDS.md) for exact XP, graduation, Codex unlocks, and reward
transaction and retry behavior.

See [PROFILE_CODEX_API.md](PROFILE_CODEX_API.md) for authenticated learner views,
assessment result release and frontend integration notes.

When adding models, import them in `migrations/env.py` so Alembic sees their metadata. Run `python -m alembic revision --autogenerate -m "describe the change"` using the virtual environment, review the revision, then run `python -m alembic upgrade head`.
