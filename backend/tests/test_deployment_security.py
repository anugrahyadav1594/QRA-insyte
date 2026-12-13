"""Security checks run only in isolated schemas or an opted-in local cluster."""

import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from secrets import token_urlsafe
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from pydantic import SecretStr
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session, sessionmaker

from app import repositories as repo
from app.config import Settings
from app.db import create_database_engine
from app.main import create_app
from app.models import AssessmentAttempt, CodexUnlock, Submission, XPTransaction
from app.services.tutorial_content import TutorialLibrary
from conftest import isolated_storage_engine
from deployment.runtime_access import runtime_access_sql
from test_assessment_flow import BASE, auth, command, finish, install, move, reference, start, unlock
from test_assessment_parity import assessment_storage, audit_api, audit_content
from test_assessment_recovery import start_ungradable
from test_auth import auth_setup
from test_replay import FixtureEvaluator, action, answer, fixture_content, send as replay_send, started
from test_rewards import finalize, grade_fixture
from test_storage import attempt, evaluated_for_constraints, user_progress


def test_readiness_queries_actual_revision_and_missing_table():
    with isolated_storage_engine("0004") as (admin, schema):
        settings = Settings()
        with TestClient(create_app(settings)) as client:
            engine = admin.execution_options(schema_translate_map={"public": schema})
            client.app.state.session_factory = sessionmaker(engine)
            assert client.get("/health").status_code == 200
            assert client.get("/health/db").status_code == 200
            assert client.get("/health/ready").status_code == 503
            with admin.begin() as connection:
                connection.execute(text(f'ALTER TABLE "{schema}".alembic_version RENAME TO hidden_version'))
            assert client.get("/health/ready").status_code == 503


def award(parent, score=None):
    score = parent.total_score if score is None else score
    return XPTransaction(user_id=parent.user_id, attempt_id=parent.id, assessment_score=score,
                         previous_best_score=0, new_best_score=score, xp_earned=score,
                         xp_balance=score, idempotency_key=str(uuid4()))


def test_db_rejects_early_or_mismatched_rewards_and_unqualified_codex(db):
    pending = attempt(db)
    with pytest.raises(IntegrityError, match="eligible evaluated"), db.begin_nested():
        repo.store(db, award(pending, 80))
    with pytest.raises(IntegrityError, match="eligible evaluated"), db.begin_nested():
        repo.store(db, CodexUnlock(user_id=pending.user_id, source_attempt_id=pending.id))
    user, _ = user_progress(db)
    failed = evaluated_for_constraints(db, user, score=100, passed=False)
    with pytest.raises(IntegrityError, match="evaluated assessment score"), db.begin_nested():
        repo.store(db, award(failed, 99))
    with pytest.raises(IntegrityError, match="qualifying assessment"), db.begin_nested():
        repo.store(db, CodexUnlock(user_id=failed.user_id, source_attempt_id=failed.id))
    with pytest.raises(IntegrityError, match="committed with assessment completion"), db.begin_nested():
        repo.store(db, award(failed))
        db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    assert repo.get_xp_award(db, user.id, failed.id) is None


def assert_terminal_answers_immutable(engine, attempt_id):
    with Session(engine) as session:
        saved = session.scalars(select(Submission).where(Submission.attempt_id == attempt_id)).first()
        assert saved is not None
        original = saved.answer_payload
        for statement in (
            update(Submission).where(Submission.id == saved.id).values(answer_payload={"answer": "tampered"}),
            delete(Submission).where(Submission.id == saved.id),
        ):
            with pytest.raises(IntegrityError, match="Terminal assessment history"), session.begin_nested():
                session.execute(statement)
        assert session.get(Submission, saved.id).answer_payload == original


def test_invalidated_and_completed_assessment_answers_are_frozen(audit_api, audit_content, monkeypatch):
    client, app, headers, engine = audit_api
    user = unlock(client, headers, engine)
    with monkeypatch.context() as context:
        submitted = start_ungradable(client, app, headers, engine, context)
        invalidated = move(client, headers, submitted, "evaluate", {"position": submitted["position"]})
        assert invalidated["status"] == "invalidated"
    assert_terminal_answers_immutable(engine, UUID(invalidated["attemptId"]))
    data, content = audit_content[0]
    completed = grade_fixture(engine, user, content, data["perfect_submissions"], UUID(invalidated["attemptId"]))
    assert finalize(engine, user, completed).score == Decimal("100")
    assert_terminal_answers_immutable(engine, completed)
    with Session(engine) as session:
        with pytest.raises(IntegrityError, match="Terminal assessment history"), session.begin_nested():
            session.execute(update(AssessmentAttempt).where(AssessmentAttempt.id == completed).values(started_at=None))


@pytest.fixture
def restricted_runtime():
    if os.getenv("INSYTE_TEST_RUNTIME_ROLE") != "1":
        pytest.skip("Opt in on a disposable local PostgreSQL cluster with INSYTE_TEST_RUNTIME_ROLE=1")
    admin_settings = Settings()
    if admin_settings.postgres_host not in ("127.0.0.1", "::1"):
        pytest.fail("Restricted-role verification requires an explicit loopback PostgreSQL cluster")
    role = "insyte_runtime_" + uuid4().hex
    password = token_urlsafe(32)
    admin = create_database_engine(admin_settings)
    try:
        with admin.begin() as connection:
            statement = sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE "
                                "NOREPLICATION NOINHERIT PASSWORD {}").format(sql.Identifier(role), sql.Literal(password))
            connection.exec_driver_sql(statement.as_string())
        with isolated_storage_engine() as (owner, schema):
            # Isolated migrations put the revision table in the application schema.
            # Production keeps it outside app RLS in public, with a read-only grant.
            with owner.begin() as connection:
                connection.exec_driver_sql(f'ALTER TABLE "{schema}".alembic_version DISABLE ROW LEVEL SECURITY')
            # The renderer emits its own atomic transaction for administrator use.
            with owner.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                connection.exec_driver_sql(runtime_access_sql(role, schema=schema, version_schema=schema))
            runtime_settings = admin_settings.model_copy(update={
                "postgres_user": role,
                "postgres_password": SecretStr(password),
            })
            yield owner, schema, runtime_settings
    finally:
        with admin.begin() as connection:
            connection.exec_driver_sql(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)).as_string())
        admin.dispose()


def test_restricted_login_can_run_all_learner_workflows(restricted_runtime, auth_setup):
    owner, schema, runtime_settings = restricted_runtime
    _, verifier, token, *_ = auth_setup
    data = reference()
    with Session(owner) as session, session.begin():
        tutorial, _ = fixture_content(session)
        assessment = install(session, data)
    settings = runtime_settings.model_copy(update={"supabase_url": verifier.issuer.removesuffix("/auth/v1")})
    app = create_app(settings, tutorial_library=TutorialLibrary(tutorial), checkpoint_evaluator=FixtureEvaluator(),
                     assessment_content=assessment)
    app.state.token_verifier = verifier
    headers = auth(token, sub=str(uuid4()))
    intruder = auth(token, sub=str(uuid4()))
    with TestClient(app) as client:
        runtime = app.state.session_factory.kw["bind"].execution_options(
            schema_translate_map={"insyte": schema, "public": schema}
        )
        app.state.session_factory = sessionmaker(runtime)
        with runtime.connect() as connection:
            assert connection.execute(text(f'SELECT version_num FROM "{schema}".alembic_version')).scalars().all() == ["0007"]
        assert client.get("/health/ready").status_code == 200
        assert client.get("/health/db").status_code == 200
        assert client.get("/api/v1/auth/me").status_code == 401
        uid = client.get("/api/v1/auth/me", headers=headers).json()["id"]
        assert client.get("/api/v1/profile", headers=headers).status_code == 200
        assert client.get("/api/v1/level1/progression", headers=headers).status_code == 200
        assert client.post("/api/v1/level1/tutorial/start", headers=headers, json={}).status_code == 200
        state = started(client, headers)
        for stage in range(1, 7):
            response = replay_send(client, headers, state, "submit", answer(state))
            assert response.status_code == 200, response.json()
            state = response.json()
            for _ in range(3 if stage == 1 else 2):
                response = replay_send(client, headers, state, "advance", action(state))
                assert response.status_code == 200, response.json()
                state = response.json()
        assert state["progression"]["assessmentEligible"]
        state = start(client, headers)
        state = move(client, headers, state, "hint", command(state, idempotencyKey=str(uuid4())))
        submitted = finish(client, headers, state, data["perfect_submissions"])
        def evaluate(_):
            return move(client, headers, submitted, "evaluate", {"position": submitted["position"]})

        with ThreadPoolExecutor(max_workers=2) as workers:
            completed, repeated = workers.map(evaluate, range(2))
        assert completed["status"] == "completed" and completed == repeated
        result = f"{BASE}/attempts/{state['attemptId']}/result"
        assert client.get(result, headers=headers).status_code == 200
        assert client.get(result, headers=intruder).status_code == 404
        assert client.get("/api/v1/codex/market-foundations", headers=headers).status_code == 200
        with Session(owner) as session:
            rewards = session.scalars(select(XPTransaction).where(XPTransaction.user_id == UUID(uid))).all()
            assert len(rewards) == 1 and rewards[0].xp_earned == Decimal("100")
            assert len(repo.list_unlocks(session, UUID(uid))) == 1


def test_runtime_blocks_ddl_catalog_writes_and_ledger_mutation(restricted_runtime):
    owner, schema, settings = restricted_runtime
    engine = create_database_engine(settings)
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == settings.postgres_user
            assert connection.execute(text("""SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole
                FROM pg_roles WHERE rolname = current_user""")).one() == (False, False, False, False)
            assert connection.scalar(text(f"""SELECT row_security_active('"{schema}".xp_transactions')"""))
        for statement in (
            f'CREATE TABLE "{schema}".unauthorized (id int)',
            'CREATE TABLE public.unauthorized (id int)',
            'CREATE ROLE insyte_unauthorized_test',
            f'ALTER TABLE "{schema}".assessment_attempts DISABLE ROW LEVEL SECURITY',
            f'DROP TABLE "{schema}".assessment_attempts',
            f'INSERT INTO "{schema}".scenarios DEFAULT VALUES',
            f'UPDATE "{schema}".submissions SET answer_payload = \'{{}}\'::jsonb',
            f'DELETE FROM "{schema}".xp_transactions',
            f'UPDATE "{schema}".codex_unlocks SET entry_id = entry_id',
            f'UPDATE "{schema}".alembic_version SET version_num = version_num',
        ):
            with pytest.raises(ProgrammingError, match="permission denied|must be owner"), engine.begin() as connection:
                connection.exec_driver_sql(statement)
        with owner.connect() as connection:
            privileges = connection.execute(text("""SELECT rolname, has_schema_privilege(rolname, :schema, 'USAGE')
                FROM pg_roles WHERE rolname IN ('anon', 'authenticated', 'service_role')"""), {"schema": schema}).all()
            assert dict(privileges) == {"anon": False, "authenticated": False, "service_role": False}
    finally:
        engine.dispose()
