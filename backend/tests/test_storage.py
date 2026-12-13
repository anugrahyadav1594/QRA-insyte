"""All fixtures are isolated, artificial test records, never historical market data."""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import inspect, select, text, update, delete
from sqlalchemy.exc import IntegrityError

from app import repositories as repo
from app.db import Base
from app.models import (
    AssessmentAttempt, AttemptCase, CodexUnlock, LevelProgress, ReplaySession,
    Scenario, ScenarioVersion, Submission, UserProfile, XPTransaction,
)


def user_progress(db):
    user = UserProfile()
    repo.store(db, user)
    progress = LevelProgress(user_id=user.id)
    repo.store(db, progress)
    return user, progress


def attempt(db, user=None):
    if user is None:
        user, _ = user_progress(db)
    record = AssessmentAttempt(user_id=user.id, scenario_set_version="test-only")
    repo.store(db, record)
    return record


def version(db, published=True, assessment_approved=False):
    scenario = Scenario()
    repo.store(db, scenario)
    # Structural sentinel data exercises constraints. It represents no market,
    # price, historical event, grading rule, or valid answer.
    record = ScenarioVersion(
        scenario_id=scenario.id, version=1, instrument="TEST_ONLY",
        timeframe="TEST_ONLY", source="isolated test fixture",
        provenance={"test_only": True, **({"catalog_approval": {"policy": 1, "uses": ["assessment"]}}
                                           if assessment_approved else {})},
        candles=[{"test_only": True}],
        answer_key={"test_only": True}, grading_config={"test_only": True},
        status="published" if published else "draft",
        validation_status="validated", usage_rights_status="approved",
        published_at=datetime.now(timezone.utc) if published else None,
    )
    repo.store(db, record)
    return record


def case(db, parent, content, order=1):
    record = AttemptCase(
        attempt_id=parent.id, case_order=order,
        scenario_id=content.scenario_id, scenario_version_id=content.id,
    )
    repo.store(db, record)
    return record


def evaluated_for_constraints(db, user, *, score=80, passed=True):
    """Synthetic storage-only rows. Application reward tests run the real evaluator."""
    record = AssessmentAttempt(user_id=user.id, scenario_set_version="test-only", blueprint={"test_only": True})
    repo.store(db, record)
    for order in range(1, 4):
        case(db, record, version(db, assessment_approved=True), order)
    record.status = "in_progress"
    db.flush()
    record.status = "submitted"
    record.submitted_at = datetime.now(timezone.utc)
    db.flush()
    record.status = "evaluated"
    record.total_score = score
    record.result = {"test_only": True}
    record.passed = passed
    record.risk_budget_correct = passed
    record.risk_per_unit_correct = record.max_position_size_correct = True
    record.evaluated_at = datetime.now(timezone.utc)
    db.flush()
    return record


def complete_for_constraints(db, parent, xp, *, unlocked):
    parent.status = "completed"
    parent.completed_at = datetime.now(timezone.utc)
    parent.reward_outcome = {
        "attempt_id": str(parent.id),
        "score": str(xp.assessment_score),
        "previous_best": str(xp.previous_best_score),
        "best_score": str(xp.new_best_score),
        "xp_earned": str(xp.xp_earned),
        "xp_balance": str(xp.xp_balance),
        "market_foundations_unlocked_this_attempt": unlocked,
    }
    db.flush()


def invalid(db, action):
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            action()
            db.flush()
            db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))


def test_migrated_structure_matches_models(storage_engine):
    engine, schema = storage_engine
    with engine.connect() as conn:
        inspector = inspect(conn)
        expected = {table.name for table in Base.metadata.tables.values()}
        assert set(inspector.get_table_names(schema=schema)) == expected | {"alembic_version"}
        assert conn.scalar(text(f'SELECT version_num FROM "{schema}".alembic_version')) == "0007"
        for table in Base.metadata.tables.values():
            assert {c["name"] for c in inspector.get_columns(table.name, schema)} == set(table.columns.keys())
            assert len(inspector.get_foreign_keys(table.name, schema)) == len(table.foreign_key_constraints)
            assert {c["name"] for c in inspector.get_check_constraints(table.name, schema)} == {
                c.name for c in table.constraints if c.__class__.__name__ == "CheckConstraint"
            }
            assert {c["name"] for c in inspector.get_unique_constraints(table.name, schema)} == {
                c.name for c in table.constraints if c.__class__.__name__ == "UniqueConstraint"
            }
            assert {i.name for i in table.indexes} <= {
                i["name"] for i in inspector.get_indexes(table.name, schema)
            }


def test_persistence_repositories_and_ownership(db):
    user, progress = user_progress(db)
    first = attempt(db, user)
    second = attempt(db, user)
    content = version(db)
    assigned = case(db, first, content)
    replay = ReplaySession(user_id=user.id, content_version="test-only", current_stage=1)
    repo.store(db, replay)
    submission = Submission(user_id=user.id, replay_session_id=replay.id, stage=1,
                            checkpoint=0, answer_payload={}, evaluation_result=None, idempotency_key="first")
    repo.store(db, submission)
    user_id, attempt_id, replay_id = user.id, first.id, replay.id
    db.commit()
    db.expire_all()
    assert repo.get_user(db, user_id).id == user_id
    assert repo.get_progress(db, user_id, for_update=True).id == progress.id
    assert len(repo.list_attempts(db, user_id)) == 2
    assert repo.get_attempt(db, user_id, attempt_id, for_update=True).user.id == user_id
    assert repo.list_cases(db, user_id, attempt_id)[0].scenario_version.id == content.id
    assert repo.get_replay(db, user_id, replay_id).id == replay_id
    assert repo.get_submission(db, user_id, "first").id == submission.id
    assert repo.get_scenario(db, content.scenario_id).versions[0].id == content.id
    assert repo.get_scenario_version(db, content.scenario_id, 1).id == content.id
    assert repo.get_attempt(db, uuid4(), attempt_id) is None
    assert repo.get_replay(db, uuid4(), replay_id) is None
    assert repo.list_cases(db, uuid4(), attempt_id) == []
    assert repo.get_submission(db, uuid4(), "first") is None
    assert first.total_score is None and first.risk_budget_correct is None
    assert second.id != first.id


@pytest.mark.parametrize("field,value", [("total_score", -1), ("total_score", 101), ("hints_used", -1), ("hints_used", 4)])
def test_score_and_hint_bounds(db, field, value):
    parent = attempt(db)
    if field == "total_score":
        content = version(db)
        for order in (1, 2, 3):
            case(db, parent, content, order)
        parent.status = "evaluated"
        parent.total_score = 50
        parent.passed = False
        parent.risk_budget_correct = False
        parent.risk_per_unit_correct = False
        parent.max_position_size_correct = False
        parent.evaluated_at = datetime.now(timezone.utc)
        db.flush()
    invalid(db, lambda: db.execute(update(AssessmentAttempt).where(AssessmentAttempt.id == parent.id).values({field: value})))


def test_unique_progress_and_foreign_key(db):
    user, _ = user_progress(db)
    invalid(db, lambda: repo.store(db, LevelProgress(user_id=user.id)))
    invalid(db, lambda: repo.store(db, LevelProgress(user_id=uuid4())))


def test_case_positions_and_matching_scenario(db):
    parent = attempt(db)
    content = version(db)
    case(db, parent, content)
    invalid(db, lambda: case(db, parent, content))
    invalid(db, lambda: case(db, parent, content, 4))
    invalid(db, lambda: repo.store(db, AttemptCase(
        attempt_id=parent.id, case_order=2, scenario_id=uuid4(), scenario_version_id=content.id
    )))


def test_exactly_three_cases_and_frozen_assignment(db):
    parent = attempt(db)
    content = version(db)
    invalid(db, lambda: db.execute(update(AssessmentAttempt).where(AssessmentAttempt.id == parent.id).values(status="in_progress")))
    assigned = [case(db, parent, content, order) for order in (1, 2, 3)]
    parent.status = "in_progress"
    db.flush()
    db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    invalid(db, lambda: db.execute(update(AttemptCase).where(AttemptCase.id == assigned[0].id).values(reused=True, reuse_reason="test")))
    invalid(db, lambda: db.execute(delete(AttemptCase).where(AttemptCase.id == assigned[0].id)))
    invalid(db, lambda: db.execute(update(AssessmentAttempt).where(AssessmentAttempt.id == parent.id).values(status="created")))


def test_published_version_immutable_and_draft_editable(db):
    published = version(db)
    invalid(db, lambda: db.execute(update(ScenarioVersion).where(ScenarioVersion.id == published.id).values(instrument="CHANGED")))
    invalid(db, lambda: db.execute(delete(ScenarioVersion).where(ScenarioVersion.id == published.id)))
    draft = version(db, published=False)
    draft.instrument = "EDITED_TEST"
    db.flush()
    invalid(db, lambda: case(db, attempt(db), draft))


def test_submissions_cannot_cross_users_or_cases(db):
    first = attempt(db)
    second = attempt(db)
    content = version(db)
    assigned = case(db, first, content)
    def submit(user_id, attempt_id, case_id, key):
        repo.store(db, Submission(user_id=user_id, attempt_id=attempt_id,
                   attempt_case_id=case_id, answer_payload={}, idempotency_key=key))
    invalid(db, lambda: submit(second.user_id, first.id, assigned.id, "wrong-user"))
    invalid(db, lambda: submit(second.user_id, second.id, assigned.id, "wrong-case"))
    submit(first.user_id, first.id, assigned.id, "valid")
    invalid(db, lambda: submit(first.user_id, first.id, assigned.id, "duplicate"))
    replay = ReplaySession(user_id=first.user_id, content_version="test", current_stage=1)
    repo.store(db, replay)
    invalid(db, lambda: repo.store(db, Submission(user_id=second.user_id, replay_session_id=replay.id,
                 stage=1, checkpoint=0, answer_payload={}, idempotency_key="wrong-replay")))


def test_duplicate_xp_unlocks_and_ownership(db):
    owner, _ = user_progress(db)
    parent = evaluated_for_constraints(db, owner)
    other = attempt(db)
    def award(attempt_id=parent.id, user_id=parent.user_id, key="award"):
        record = XPTransaction(user_id=user_id, attempt_id=attempt_id, assessment_score=80,
              previous_best_score=0, new_best_score=80, xp_earned=80, xp_balance=80, idempotency_key=key)
        repo.store(db, record)
        return record
    invalid(db, lambda: award(user_id=other.user_id))
    xp = award()
    invalid(db, lambda: award(key="different"))
    invalid(db, lambda: award(attempt_id=other.id, user_id=other.user_id))
    unlock = CodexUnlock(user_id=parent.user_id, source_attempt_id=parent.id)
    repo.store(db, unlock)
    invalid(db, lambda: repo.store(db, CodexUnlock(user_id=parent.user_id, source_attempt_id=parent.id)))
    invalid(db, lambda: repo.store(db, CodexUnlock(user_id=other.user_id, source_attempt_id=parent.id)))
    complete_for_constraints(db, parent, xp, unlocked=True)
    db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    assert repo.get_xp_award(db, parent.user_id, parent.id).xp_earned == 80
    assert len(repo.list_unlocks(db, parent.user_id)) == 1
    invalid(db, lambda: db.execute(delete(CodexUnlock).where(CodexUnlock.id == unlock.id)))
    invalid(db, lambda: db.execute(update(XPTransaction).values(xp_earned=0)))


def test_transaction_rollback(db):
    user, progress = user_progress(db)
    user_id = user.id
    attempt(db, user)
    db.rollback()
    assert repo.get_user(db, user_id) is None
    assert repo.get_progress(db, user_id) is None
    assert repo.list_attempts(db, user_id) == []


def test_progress_preserves_achievements(db):
    user, progress = user_progress(db)
    progress.completed_stages = [1, 2, 3, 4, 5, 6]
    progress.tutorial_completed = True
    progress.tutorial_completed_at = datetime.now(timezone.utc)
    progress.graduated = True
    progress.graduated_at = datetime.now(timezone.utc)
    progress.best_score = 85
    db.flush()
    invalid(db, lambda: db.execute(update(LevelProgress).where(LevelProgress.id == progress.id).values(best_score=70)))
    invalid(db, lambda: db.execute(update(LevelProgress).where(LevelProgress.id == progress.id).values(completed_stages=[1])))
    invalid(db, lambda: db.execute(update(LevelProgress).where(LevelProgress.id == progress.id).values(graduated=False, graduated_at=None)))
    invalid(db, lambda: db.execute(delete(LevelProgress).where(LevelProgress.id == progress.id)))


def test_api_roles_have_no_storage_access(storage_engine):
    engine, schema = storage_engine
    with engine.connect() as conn:
        for role in ("anon", "authenticated", "service_role"):
            if conn.scalar(text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname=:role)"), {"role": role}):
                assert not conn.scalar(text("SELECT has_schema_privilege(:role,:schema,'USAGE')"), {"role": role, "schema": schema})
                for table in Base.metadata.tables.values():
                    assert not conn.scalar(text("SELECT has_table_privilege(:role,:table,'SELECT')"),
                                           {"role": role, "table": f"{schema}.{table.name}"})
        assert conn.scalar(text("SELECT bool_and(relrowsecurity) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=:schema AND c.relname <> 'alembic_version' AND c.relkind='r'"), {"schema": schema})


@pytest.mark.parametrize("score", [0, 100])
def test_valid_evaluated_score_boundaries(db, score):
    parent = attempt(db)
    content = version(db)
    for order in (1, 2, 3):
        case(db, parent, content, order)
    parent.status = "evaluated"
    parent.total_score = score
    parent.hints_used = 3
    parent.passed = False
    parent.risk_budget_correct = False
    parent.risk_per_unit_correct = False
    parent.max_position_size_correct = False
    parent.evaluated_at = datetime.now(timezone.utc)
    db.flush()
    db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    assert parent.total_score == score
    assert parent.risk_budget_correct is False


def test_submission_idempotency_and_checkpoint_uniqueness(db):
    user, _ = user_progress(db)
    replay = ReplaySession(user_id=user.id, content_version="test", current_stage=1)
    repo.store(db, replay)
    def submit(checkpoint, key):
        repo.store(db, Submission(user_id=user.id, replay_session_id=replay.id,
                   stage=1, checkpoint=checkpoint, answer_payload={}, idempotency_key=key))
    submit(0, "unique")
    invalid(db, lambda: submit(1, "unique"))
    invalid(db, lambda: submit(0, "different"))


@pytest.mark.parametrize("field", ["xp_earned", "xp_balance"])
def test_negative_xp_rejected(db, field):
    user, _ = user_progress(db)
    parent = evaluated_for_constraints(db, user, score=0, passed=False)
    record = XPTransaction(user_id=parent.user_id, attempt_id=parent.id, assessment_score=0,
             previous_best_score=0, new_best_score=0, xp_earned=0, xp_balance=0, idempotency_key="negative")
    setattr(record, field, -1)
    invalid(db, lambda: repo.store(db, record))


def test_incomplete_evaluation_rejected(db):
    parent = attempt(db)
    invalid(db, lambda: db.execute(update(AssessmentAttempt).where(
        AssessmentAttempt.id == parent.id).values(status="evaluated")))


def test_duplicate_stages_and_incomplete_tutorial_rejected(db):
    user, progress = user_progress(db)
    invalid(db, lambda: db.execute(update(LevelProgress).where(
        LevelProgress.id == progress.id).values(completed_stages=[1, 1])))
    invalid(db, lambda: db.execute(update(LevelProgress).where(
        LevelProgress.id == progress.id).values(tutorial_completed=True, tutorial_completed_at=datetime.now(timezone.utc))))


def test_publishing_requires_validation_and_rights(db):
    content = version(db, published=False)
    invalid(db, lambda: db.execute(update(ScenarioVersion).where(
        ScenarioVersion.id == content.id).values(status="published", validation_status="pending",
                                                published_at=datetime.now(timezone.utc))))
    invalid(db, lambda: db.execute(update(ScenarioVersion).where(
        ScenarioVersion.id == content.id).values(status="published", usage_rights_status="pending",
                                                published_at=datetime.now(timezone.utc))))
