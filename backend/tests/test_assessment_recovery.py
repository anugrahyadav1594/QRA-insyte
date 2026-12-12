"""Recovery and grading-version integration on isolated PostgreSQL schemas."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import CurrentUser
from app.api.replay import ReplayWriteLimit
from app.models import AssessmentAttempt, CodexUnlock, LevelProgress, Submission, XPTransaction
from app.services import assessment as orchestration
from app.services.assessment import AssessmentError, AssessmentService
from app.services.assessment_content import CHECKLIST_EVALUATOR_VERSION, RUBRIC_V2_SUFFIX, AssessmentContent
from app.services.assessment_precision import ContentError
from test_assessment_flow import BASE, auth, command, finish, move, reference, send, start, unlock
from test_assessment_parity import DECOY, approved_fixture, assessment_storage, audit_api, audit_content, auth_setup


def start_ungradable(client, app, headers, db, monkeypatch, *, initial_retry=None):
    data = reference()
    data["blueprint"]["cases"][0]["questions"][1]["full_credit_iou"] = "2"
    with Session(db) as session, session.begin():
        app.state.assessment_content = approved_fixture(session, data)
    with monkeypatch.context() as legacy_release:
        legacy_release.setattr(orchestration, "preflight", lambda *_: None)
        fields = {"retryFromAttemptId": str(initial_retry)} if initial_retry else {}
        initial = start(client, headers, **fields)
        assert send(client, headers, initial, "evaluate", {"position": initial["position"]}).status_code == 409
    return finish(client, headers, initial, data["perfect_submissions"])


@pytest.mark.parametrize("graduated", [False, True])
def test_confirmed_failure_is_terminal_preserves_state_and_releases_retry(
    audit_api, audit_content, auth_setup, monkeypatch, graduated,
):
    client, app, headers, db = audit_api
    # Pack multiple full attempts into one test without exercising the independent throttle.
    app.state.assessment_write_limit = ReplayWriteLimit(requests=120)
    data, next_content = audit_content[0]
    user_id = unlock(client, headers, db, graduated=graduated)
    previous = None
    if graduated:
        # Set up a completed historical attempt and rewards to verify their preservation.
        correct = finish(client, headers, start(client, headers), data["perfect_submissions"])
        move(client, headers, correct, "evaluate", {"position": correct["position"]})
        previous = UUID(correct["attemptId"])
        with Session(db) as session, session.begin():
            attempt = session.get(AssessmentAttempt, previous)
            attempt.status = "completed"
            attempt.completed_at = orchestration.now()
            attempt.progress.best_score = 100
            session.add(XPTransaction(user_id=user_id, attempt_id=previous, assessment_score=100, previous_best_score=0,
                                      new_best_score=100, xp_earned=100, xp_balance=100, idempotency_key=str(uuid4())))
            session.add(CodexUnlock(user_id=user_id, source_attempt_id=previous))
    submitted = start_ungradable(client, app, headers, db, monkeypatch, initial_retry=previous)
    attempt_id = UUID(submitted["attemptId"])
    with Session(db) as session:
        attempt = session.get(AssessmentAttempt, attempt_id)
        blueprint = deepcopy(attempt.blueprint)
        version = attempt.scenario_set_version
        assignments = [(row.id, row.scenario_version_id) for row in attempt.cases]
        answers = {row.id: deepcopy(row.answer_payload) for row in
                   session.scalars(select(Submission).where(Submission.attempt_id == attempt_id))}
    foreign = auth(auth_setup[2], sub=str(uuid4()))
    body = {"position": submitted["position"]}
    assert send(client, foreign, submitted, "evaluate", body).status_code == 404
    assert send(client, headers, submitted, "invalidate", body).status_code == 404
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _: move(client, headers, submitted, "evaluate", body), range(2)))
    assert results[0] == results[1]
    invalidated = results[0]
    assert invalidated["status"] == "invalidated" and invalidated["invalidationReason"] == "invalid_assessment_content"
    assert invalidated["invalidatedAt"] and not invalidated["rewardsPending"] and invalidated["allowedActions"] == []
    assert client.get(f"{BASE}/attempts/{attempt_id}", headers=headers).json() == invalidated
    assert client.get(f"{BASE}/attempts/current", headers=headers).status_code == 404
    entry = client.get(f"{BASE}/entry", headers=headers).json()
    assert entry["assessmentEligible"] and entry["retryFromAttemptId"] == str(attempt_id)
    assert entry["lastCompletedAttemptId"] == (str(previous) if previous else None)
    with Session(db) as session, session.begin():
        attempt = session.get(AssessmentAttempt, attempt_id)
        assert attempt.blueprint == blueprint and attempt.scenario_set_version == version
        assert [(row.id, row.scenario_version_id) for row in attempt.cases] == assignments
        assert all(row.status == "submitted" for row in attempt.cases)
        assert attempt.total_score is attempt.result is attempt.passed is None
        persisted = session.scalars(select(Submission).where(Submission.attempt_id == attempt_id)).all()
        assert {row.id: row.answer_payload for row in persisted} == answers
        assert all(row.evaluation_result is None for row in persisted)
        assert attempt.progress.state == ("graduated" if graduated else "assessment_available")
        assert attempt.progress.completed_stages == [1, 2, 3, 4, 5, 6]
        assert attempt.progress.graduated is graduated
        rewards = session.scalars(select(XPTransaction).where(XPTransaction.user_id == user_id)).all()
        unlocks = session.scalars(select(CodexUnlock).where(CodexUnlock.user_id == user_id)).all()
        assert [row.attempt_id for row in rewards] == ([previous] if graduated else [])
        assert [row.source_attempt_id for row in unlocks] == ([previous] if graduated else [])
        if graduated:
            assert attempt.progress.best_score == 100
        with pytest.raises(AssessmentError, match="conflicts"):
            AssessmentService(session, CurrentUser(user_id), None).for_reward_finalization(attempt_id)
        with pytest.raises(IntegrityError, match="Invalidated assessments cannot receive rewards"), session.begin_nested():
            session.add(XPTransaction(user_id=user_id, attempt_id=attempt_id, assessment_score=1, previous_best_score=0,
                                      new_best_score=1, xp_earned=1, xp_balance=1, idempotency_key=str(uuid4())))
            session.flush()
        with pytest.raises(IntegrityError, match="Invalidated assessments cannot receive rewards"), session.begin_nested():
            session.add(CodexUnlock(user_id=user_id, source_attempt_id=attempt_id))
            session.flush()
        with pytest.raises(IntegrityError, match="Invalidated assessments are immutable"), session.begin_nested():
            session.execute(update(AssessmentAttempt).where(AssessmentAttempt.id == attempt_id).values(status="submitted"))
    app.state.assessment_content = next_content
    retry = start(client, headers, retryFromAttemptId=str(attempt_id))
    assert retry["attemptId"] != str(attempt_id)
    assert move(client, headers, submitted, "evaluate", body) == invalidated


def test_invalidation_rollback_and_unexpected_failure_are_retryable(audit_api, monkeypatch):
    client, app, headers, db = audit_api
    user = unlock(client, headers, db)
    state = start_ungradable(client, app, headers, db, monkeypatch)
    body = {"position": state["position"]}

    def unexpected(*_):
        raise ValueError("synthetic unexpected evaluator exception")

    original_snapshot = AssessmentService._snapshot

    def fail_after_flush(service, attempt):
        if attempt.status == "invalidated":
            raise AssessmentError(503, "synthetic failure after invalidation flush")
        return original_snapshot(service, attempt)

    with monkeypatch.context() as temporary:
        temporary.setattr(orchestration, "evaluate_pinned", unexpected)
        assert send(client, headers, state, "evaluate", body).status_code == 503
    with monkeypatch.context() as temporary:
        temporary.setattr(AssessmentService, "_snapshot", fail_after_flush)
        assert send(client, headers, state, "evaluate", body).status_code == 503
    assert client.get(f"{BASE}/attempts/current", headers=headers).json() == state
    with Session(db) as session:
        progress = session.scalar(select(LevelProgress).where(LevelProgress.user_id == user))
        assert progress.state == "assessment_in_progress"
        record = session.get(AssessmentAttempt, UUID(state["attemptId"]))
        assert record.invalidated_at is record.invalidation_reason is None
    assert move(client, headers, state, "evaluate", body)["status"] == "invalidated"


@pytest.mark.parametrize("legacy", [False, True])
def test_checklist_version_in_pinned_attempt_controls_actual_grade(audit_api, monkeypatch, legacy):
    client, app, headers, db = audit_api
    data = reference()
    if not legacy:
        data["rubric_version"] += RUBRIC_V2_SUFFIX
        data["blueprint"]["cases"][2]["questions"][3]["checklist_distractors"] = {DECOY: "1.25"}
    with Session(db) as session, session.begin():
        app.state.assessment_content = approved_fixture(session, data, legacy_distractors=legacy)
    unlock(client, headers, db)
    if legacy:
        assert client.post(f"{BASE}/attempts", headers=headers).status_code == 503
    with monkeypatch.context() as previous_release:
        if legacy:
            previous_release.setattr(orchestration, "preflight", lambda *_: None)
        initial = start(client, headers)
    answers = deepcopy(data["perfect_submissions"])
    answers["c3_rationale"].append(DECOY)
    app.state.assessment_content = None  # The current manifest cannot override the pinned grading version.
    submitted = finish(client, headers, initial, answers)
    move(client, headers, submitted, "evaluate", {"position": submitted["position"]})
    with Session(db) as session:
        stored = session.get(AssessmentAttempt, UUID(submitted["attemptId"]))
        item = next(row for row in stored.result["question_results"] if row["question_id"] == "c3_rationale")
        assert (item["awarded_marks"], item["reason_code"], item["is_correct"]) == (
            ("5", "EXACT_MATCH", True) if legacy else ("3.75", "WITHIN_TOLERANCE", False)
        )


def test_parallel_retry_cannot_invalidate_a_successfully_graded_attempt(audit_api, audit_content, monkeypatch):
    client, _, headers, db = audit_api
    data, _ = audit_content[0]
    unlock(client, headers, db)
    submitted = finish(client, headers, start(client, headers), data["perfect_submissions"])
    evaluate_once = orchestration.evaluate_pinned
    calls = 0

    def grade_or_fail(*args):
        nonlocal calls
        calls += 1
        if calls > 1:
            raise ContentError("synthetic failure from a second evaluation")
        return evaluate_once(*args)

    monkeypatch.setattr(orchestration, "evaluate_pinned", grade_or_fail)
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _: move(client, headers, submitted, "evaluate",
                                                 {"position": submitted["position"]}), range(2)))
    assert calls == 1 and results[0] == results[1]
    assert results[0]["status"] == "evaluated" and results[0]["invalidationReason"] is None


def test_v2_requires_matching_rubric_and_exact_authored_distractors(audit_api, audit_content):
    client, app, headers, db = audit_api
    data, original = audit_content[0]
    with pytest.raises(ValueError, match="versions do not match"):
        AssessmentContent.model_validate({**original.model_dump(), "evaluator_version": CHECKLIST_EVALUATOR_VERSION})
    data = deepcopy(data)
    data["rubric_version"] += RUBRIC_V2_SUFFIX
    data["blueprint"]["cases"][2]["questions"][3]["checklist_distractors"] = {"unadvertised-option": "1"}
    with Session(db) as session, session.begin():
        app.state.assessment_content = approved_fixture(session, data)
    unlock(client, headers, db)
    assert client.post(f"{BASE}/attempts", headers=headers).status_code == 503
    assert client.get(f"{BASE}/attempts/current", headers=headers).status_code == 404
