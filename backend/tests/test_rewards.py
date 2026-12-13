"""Reward checks use Sakshi's fixture and temporary PostgreSQL schemas only."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, localcontext
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command as alembic
from alembic.config import Config
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.models import AssessmentAttempt, CodexUnlock, LevelProgress, Submission, XPTransaction
from app.schemas.assessment import AssessmentPosition, StartAssessment
from app.services import assessment
from app.services.assessment import AssessmentError, AssessmentService
from app.services.rewards import RewardFinalizer, exact_xp
from conftest import isolated_storage_engine
from test_assessment_flow import BASE, auth, finish, move, send, start, unlock
from test_assessment_parity import DECOY, TWO_WRONG, assessment_storage, audit_api, audit_content, auth_setup
from test_assessment_recovery import start_ungradable


def grade_fixture(db, user_id, content, answers, previous=None, *, corrupt_total=False):
    """Seed synthetic answers for faster sequence tests, then run the real pinned evaluator."""
    content = content.model_copy(update={"reuse_reason": "Synthetic test scenario reuse"})
    with Session(db) as session, session.begin():
        service = AssessmentService(session, CurrentUser(user_id), content)
        start_state = service.start(StartAssessment(retryFromAttemptId=previous))
        attempt = session.get(AssessmentAttempt, start_state.attemptId)
        blueprint, cases = service._blueprint(attempt)
        for case, authored in zip(cases, blueprint.cases, strict=True):
            case.status = "submitted"
            session.add_all([
                Submission(user_id=user_id, attempt_id=attempt.id, attempt_case_id=case.id, question_id=question.id,
                           idempotency_key=str(uuid4()), answer_payload={"answer": answers[question.id]})
                for question in authored.questions
            ])
        attempt.status = "submitted"
        attempt.submitted_at = assessment.now()
        session.flush()
        if corrupt_total:
            # Exercise a bad aggregate from an old writer without mutating an immutable result.
            result = assessment.evaluate_pinned(blueprint, [service._scenario(case) for case in blueprint.cases], answers)
            attempt.result, attempt.total_score = result.model_dump(mode="json"), Decimal("99")
            for flag, value in result.critical_flags.model_dump().items():
                setattr(attempt, flag, value)
            attempt.passed = True
            attempt.evaluated_at = assessment.now()
            attempt.status = "evaluated"
            for case in cases:
                case.status = "evaluated"
        else:
            state = service.evaluate(attempt.id, AssessmentPosition(position=service._position(attempt, None)))
            assert state.status == "evaluated"
        return attempt.id


def finalize(db, user_id, attempt_id):
    with Session(db) as session, session.begin():
        return RewardFinalizer(session, CurrentUser(user_id)).finalize(attempt_id)


def test_differential_sequence_zero_ledger_and_historical_receipts(audit_api, audit_content):
    client, _, headers, db = audit_api
    data, content = audit_content[0]
    user = unlock(client, headers, db)
    cases = [
        (65, 65, {"c1_structure": DECOY, "c1_setup": DECOY, "c3_stop": "1"}),
        (82, 17, {"c3_stop": "1", "c3_rationale": ["structure_confirmed"]}),
        (79, 0, {"c1_structure": DECOY, "c3_setup": DECOY, "c3_rationale": ["risk_bounded", "structure_confirmed"]}),
        (90, 8, {"c3_pos_size": 99}),
        (90, 0, {"c3_pos_size": 99}),
    ]
    previous = None
    receipts = []
    balance = Decimal(0)
    for score, xp, changes in cases:
        attempt = grade_fixture(db, user, content, {**data["perfect_submissions"], **changes}, previous)
        receipt = finalize(db, user, attempt)
        balance += xp
        assert (receipt.score, receipt.xp_earned, receipt.best_score, receipt.xp_balance) == (score, xp, balance, balance)
        assert receipt.previous_best == (receipts[-1].best_score if receipts else 0)
        assert receipt.passed is (score == 82)
        assert receipt.graduated_this_attempt is (score == 82)
        assert receipt.graduated is (score != 65)
        assert receipt.market_foundations_unlocked_this_attempt is (score == 82)
        assert receipt.market_initiate_awarded_this_attempt is (score == 82)
        assert receipt.market_initiate_entitled is receipt.graduated
        assert finalize(db, user, attempt) == receipt
        receipts.append(receipt)
        previous = attempt
    for saved in receipts:
        assert finalize(db, user, saved.attempt_id) == saved
    with Session(db) as session:
        ledger = session.scalars(select(XPTransaction).where(XPTransaction.user_id == user)).all()
        unlocks = session.scalars(select(CodexUnlock).where(CodexUnlock.user_id == user)).all()
        progress = session.scalar(select(LevelProgress).where(LevelProgress.user_id == user))
        assert len(ledger) == 5 and [row.xp_earned for row in ledger].count(0) == 2
        assert len(unlocks) == 1 and unlocks[0].source_attempt_id == receipts[1].attempt_id
        assert progress.best_score == 90 and progress.state == "graduated"
        assert progress.completed_stages == [1, 2, 3, 4, 5, 6]


def test_exactly_80_graduates_without_xp_and_later_success_does_not_reissue(audit_api, audit_content):
    client, _, headers, db = audit_api
    data, content = audit_content[0]
    uid = unlock(client, headers, db)
    perfect = data["perfect_submissions"]
    first = grade_fixture(db, uid, content, {**perfect, "c3_pos_size": 99})
    previous = finalize(db, uid, first)
    assert previous.score == 90 and previous.xp_earned == 90 and not previous.graduated
    assert client.get(f"{BASE}/entry", headers=headers).json()["state"] == "assessment_available"
    first_pass = grade_fixture(db, uid, content, {**perfect, **TWO_WRONG}, first)
    receipt = finalize(db, uid, first_pass)
    assert receipt.score == 80 and receipt.xp_earned == 0 and receipt.graduated_this_attempt
    later = grade_fixture(db, uid, content, perfect, first_pass)
    improved = finalize(db, uid, later)
    assert improved.xp_earned == 10 and improved.graduated and not improved.graduated_this_attempt
    assert not improved.market_foundations_unlocked_this_attempt and not improved.market_initiate_awarded_this_attempt
    with Session(db) as session:
        assert session.scalars(select(CodexUnlock).where(CodexUnlock.user_id == uid)).one().source_attempt_id == first_pass


def test_exact_reward_arithmetic_ignores_ambient_decimal_precision():
    with localcontext() as ctx:
        ctx.prec = 4
        earned, balance = exact_xp(Decimal("79.99999999999583333333333681"),
                                   Decimal("79.99999999999583333333333679"),
                                   Decimal("987654321123456789.987654321123456789"))
    assert earned == Decimal("0.00000000000000000000000002")
    assert balance == Decimal("987654321123456789.98765432112345678900000002")


@pytest.mark.parametrize("qid,flag", [
    ("c1_risk_budget", "risk_budget_correct"),
    ("c2_risk_per_unit", "risk_per_unit_correct"),
    ("c3_pos_size", "max_position_size_correct"),
])
def test_hypothetical_perfect_score_with_failed_critical_flag_cannot_graduate(
    audit_api, audit_content, monkeypatch, qid, flag,
):
    client, _, headers, db = audit_api
    data, content = audit_content[0]
    user = unlock(client, headers, db)
    evaluator = assessment.evaluate_pinned

    def synthetic_persisted_result(*args):
        result = evaluator(*args)
        rows = [row.model_copy(update={"is_correct": False}) if row.question_id == qid else row
                for row in result.question_results]
        flags = result.critical_flags.model_copy(update={flag: False})
        return result.model_copy(update={"question_results": rows, "critical_flags": flags})

    monkeypatch.setattr(assessment, "evaluate_pinned", synthetic_persisted_result)
    aid = grade_fixture(db, user, content, data["perfect_submissions"])
    receipt = finalize(db, user, aid)
    assert receipt.score == receipt.xp_earned == 100
    assert getattr(receipt.critical_flags, flag) is False
    assert not receipt.passed and not receipt.graduated and not receipt.market_foundations_unlocked


def test_multiple_exact_fractional_improvements_and_concurrent_retries(audit_api, audit_content):
    client, _, headers, db = audit_api
    data, content = audit_content[1]
    uid = unlock(client, headers, db)
    first = grade_fixture(db, uid, content, {**data["perfect_submissions"], "c2_stop": "201.90"})
    second_score = Decimal("98.54166666666666666666666667")
    with ThreadPoolExecutor(max_workers=3) as pool:
        receipts = list(pool.map(lambda _: finalize(db, uid, first), range(3)))
    assert receipts[0] == receipts[1] == receipts[2]
    assert receipts[0].xp_earned == Decimal("98.33333333333333333333333333")
    second = grade_fixture(db, uid, content, {**data["perfect_submissions"], "c2_stop": "201.85"}, first)
    receipt = finalize(db, uid, second)
    assert receipt.xp_balance == receipt.best_score == second_score
    assert receipt.xp_earned == Decimal("0.20833333333333333333333334")
    third = grade_fixture(db, uid, content, {**data["perfect_submissions"], "c2_stop": "201.80"}, second)
    receipt = finalize(db, uid, third)
    assert receipt.xp_balance == receipt.best_score == Decimal("98.750")
    assert receipt.xp_earned == Decimal("0.20833333333333333333333333")
    with Session(db) as session:
        rows = session.scalars(select(XPTransaction).where(XPTransaction.user_id == uid)).all()
        assert len(rows) == 3
        assert next(row for row in rows if row.attempt_id == second).xp_balance == second_score
        assert session.scalar(select(LevelProgress.best_score).where(LevelProgress.user_id == uid)) == receipt.best_score


def test_reward_rollback_keeps_evaluation_and_retries_without_grading(audit_api, audit_content, auth_setup, monkeypatch):
    client, _, headers, db = audit_api
    data, _ = audit_content[0]
    user = unlock(client, headers, db)
    first = start(client, headers)
    with pytest.raises(AssessmentError, match="conflicts"):
        finalize(db, user, UUID(first["attemptId"]))
    submitted = finish(client, headers, first, data["perfect_submissions"])
    command = {"position": submitted["position"]}
    public = send(client, auth(auth_setup[2], sub=str(uuid4())), submitted, "evaluate", command)
    assert public.status_code == 404
    actual = RewardFinalizer.finalize

    def fail_after_flush(self, attempt_id):
        assert actual(self, attempt_id).xp_earned == 100
        raise RuntimeError("synthetic failure after XP, graduation, Codex and receipt writes")

    with monkeypatch.context() as ctx:
        ctx.setattr(RewardFinalizer, "finalize", fail_after_flush)
        assert send(client, headers, submitted, "evaluate", command).status_code == 503
    attempt_id = UUID(submitted["attemptId"])
    pending = client.get(f"{BASE}/attempts/current", headers=headers).json()
    assert pending["status"] == "evaluated" and pending["rewardsPending"]
    assert start(client, headers) == pending
    with Session(db) as session:
        attempt = session.get(AssessmentAttempt, attempt_id)
        existing_evaluation = attempt.result
        assert attempt.reward_outcome is attempt.completed_at is None
        assert attempt.progress.best_score is None and attempt.progress.state == "assessment_in_progress"
        assert not attempt.progress.graduated
        assert session.scalar(select(XPTransaction).where(XPTransaction.user_id == user)) is None
        assert session.scalar(select(CodexUnlock).where(CodexUnlock.user_id == user)) is None

    def never_regrade(*_):
        pytest.fail("Reward retry must not run analytics again")

    monkeypatch.setattr(assessment, "evaluate_pinned", never_regrade)
    done = move(client, headers, pending, "evaluate", {"position": pending["position"]})
    assert done["status"] == "completed" and not done["rewardsPending"]
    assert move(client, headers, submitted, "evaluate", command) == done
    with Session(db) as session:
        attempt = session.get(AssessmentAttempt, attempt_id)
        assert attempt.result == existing_evaluation
        with pytest.raises(IntegrityError, match="Finalized assessment rewards are immutable"), session.begin_nested():
            session.execute(update(AssessmentAttempt).where(AssessmentAttempt.id == attempt_id).values(reward_outcome={}))


def test_inconsistent_verified_record_cannot_complete_or_issue_rewards(audit_api, audit_content):
    client, _, headers, db = audit_api
    data, content = audit_content[0]
    user = unlock(client, headers, db)
    aid = grade_fixture(db, user, content, data["perfect_submissions"], corrupt_total=True)
    with pytest.raises(AssessmentError, match="inconsistent"):
        finalize(db, user, aid)
    with Session(db) as session:
        with pytest.raises(IntegrityError, match="requires matching reward records"), session.begin_nested():
            session.execute(update(AssessmentAttempt).where(AssessmentAttempt.id == aid)
                            .values(status="completed", completed_at=assessment.now()))
        attempt = session.get(AssessmentAttempt, aid)
        assert attempt.status == "evaluated" and attempt.reward_outcome is None
        assert session.scalar(select(XPTransaction).where(XPTransaction.attempt_id == aid)) is None


def test_invalidated_attempt_is_never_rewardable(audit_api, monkeypatch):
    client, app, headers, db = audit_api
    uid = unlock(client, headers, db)
    submitted = start_ungradable(client, app, headers, db, monkeypatch)
    assert move(client, headers, submitted, "evaluate", {"position": submitted["position"]})["status"] == "invalidated"
    with pytest.raises(AssessmentError, match="conflicts"):
        finalize(db, uid, UUID(submitted["attemptId"]))


def test_migrations_0005_through_0007_preserve_existing_records_and_rls():
    with isolated_storage_engine("0004") as (db, schema):
        uid, pid, aid, xid = (uuid4() for _ in range(4))
        setup = {"uid": uid, "pid": pid, "aid": aid, "xid": xid}
        with db.begin() as conn:
            conn.execute(text(f'INSERT INTO "{schema}".user_profiles(id) VALUES (:uid)'), setup)
            conn.execute(text(f'INSERT INTO "{schema}".level_progress(id,user_id,best_score) VALUES (:pid,:uid,65.25)'), setup)
            conn.execute(text(f"""INSERT INTO "{schema}".assessment_attempts(id,user_id,scenario_set_version)
                VALUES (:aid,:uid,'synthetic-existing-assessment')"""), setup)
            conn.execute(text(f"""INSERT INTO "{schema}".xp_transactions(id,user_id,attempt_id,assessment_score,
                previous_best_score,new_best_score,xp_earned,xp_balance,idempotency_key)
                VALUES (:xid,:uid,:aid,65.25,0,65.25,65.25,65.25,'synthetic-existing-xp')"""), setup)
        cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        for revision in ("0005", "0006"):
            with db.begin() as conn:
                cfg.attributes.update(connection=conn, test_schema=schema)
                alembic.upgrade(cfg, revision)
                assert conn.scalar(text(f'SELECT version_num FROM "{schema}".alembic_version')) == revision
                assert conn.scalar(text(f'SELECT best_score FROM "{schema}".level_progress WHERE id=:pid'), setup) == Decimal("65.25")
                assert conn.scalar(text(f'SELECT xp_balance FROM "{schema}".xp_transactions WHERE id=:xid'), setup) == Decimal("65.25")
        with db.connect() as conn:
            exact = conn.execute(text("""SELECT column_name,numeric_scale FROM information_schema.columns
                WHERE table_schema=:schema AND (table_name='xp_transactions' AND data_type='numeric'
                OR table_name='level_progress' AND column_name='best_score')"""), {"schema": schema}).all()
            assert len(exact) == 6 and all(scale is None for _, scale in exact)
            assert conn.scalar(text("""SELECT count(*) FROM pg_class c JOIN pg_namespace n ON c.relnamespace=n.oid
                WHERE n.nspname=:schema AND c.relkind='r' AND c.relname <> 'alembic_version' AND c.relrowsecurity"""),
                {"schema": schema}) == 10
        for bad in ("Infinity", "NaN"):
            with pytest.raises(IntegrityError, match="ck_xp_finite"), db.begin() as conn:
                params = {**setup, "aid": uuid4(), "xid": uuid4(), "bad": bad}
                conn.execute(text(f"""INSERT INTO "{schema}".assessment_attempts(id,user_id,scenario_set_version)
                    VALUES (:aid,:uid,'synthetic-nonfinite-check')"""), params)
                conn.execute(text(f"""INSERT INTO "{schema}".xp_transactions(id,user_id,attempt_id,assessment_score,
                    previous_best_score,new_best_score,xp_earned,xp_balance,idempotency_key)
                    VALUES (:xid,:uid,:aid,65.25,0,65.25,CAST(:bad AS numeric),CAST(:bad AS numeric),'synthetic-nonfinite-xp')"""), params)
        with db.begin() as conn:
            cfg.attributes.update(connection=conn, test_schema=schema)
            alembic.upgrade(cfg, "0007")
            assert conn.scalar(text(f'SELECT version_num FROM "{schema}".alembic_version')) == "0007"
            assert conn.scalar(text(f'SELECT xp_balance FROM "{schema}".xp_transactions WHERE id=:xid'), setup) == Decimal("65.25")
