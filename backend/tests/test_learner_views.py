"""Public read contracts against isolated PostgreSQL and synthetic assessment content."""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AssessmentAttempt, CodexUnlock, LevelProgress, XPTransaction
from app.services import assessment
from app.services.learner_views import ApprovedCodexContent, LearnerPublication, QuestionResultRelease
from app.services.rewards import RewardFinalizer
from test_assessment_flow import BASE, auth, finish, send, start, unlock
from test_assessment_parity import TWO_WRONG, assessment_storage, audit_api, audit_content, auth_setup
from test_assessment_recovery import start_ungradable
from test_rewards import finalize, grade_fixture

PROFILE = "/api/v1/profile"
CODEX = "/api/v1/codex/market-foundations"


def result_path(attempt):
    return f"{BASE}/attempts/{attempt}/result"


def response_json(client, path, headers):
    response = client.get(path, headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def reward_counts(db, user_id):
    with Session(db) as session:
        return tuple(session.scalar(select(func.count()).select_from(model).where(model.user_id == user_id))
                     for model in (LevelProgress, XPTransaction, CodexUnlock))


@pytest.mark.parametrize("path", [PROFILE, CODEX, result_path(uuid4())])
def test_public_views_require_bearer_authentication(audit_api, path):
    client, _, _, _ = audit_api
    assert client.get(path).status_code == 401
    response = client.get(path, headers={"Authorization": "Bearer invalid"})
    assert response.status_code == 401 and response.headers["www-authenticate"] == "Bearer"


def test_new_profile_and_locked_codex_are_read_only(audit_api):
    client, app, headers, db = audit_api
    app.state.learner_publication = LearnerPublication(
        market_foundations=ApprovedCodexContent(summary="Synthetic locked summary", body="Synthetic locked content"),
    )
    profile = response_json(client, PROFILE, headers)
    assert profile == {
        "id": client.get("/api/v1/auth/me", headers=headers).json()["id"],
        "xpBalance": "0", "state": "not_started", "completedStages": [], "completedStagesCount": 0,
        "totalStages": 6, "tutorialCompleted": False, "bestAssessmentScore": None, "graduated": False,
        "badgeUnlocked": False, "badgeName": "Market Initiate",
    }
    codex = response_json(client, CODEX, headers)
    assert codex == {
        "id": "market-foundations", "title": "Market Foundations", "unlocked": False, "unlockedAt": None,
        "badgeUnlocked": False, "badgeName": "Market Initiate",
        "unlockRequirements": {"minimumScore": "80", "maximumScore": "100", "requiredCriticalChecks": [
            "risk_budget_correct", "risk_per_unit_correct", "max_position_size_correct",
        ]},
        "contentAvailable": False, "summary": None, "content": None,
    }
    assert response_json(client, PROFILE, headers) == profile
    assert response_json(client, CODEX, headers) == codex
    assert reward_counts(db, UUID(profile["id"])) == (0, 0, 0)


@pytest.mark.parametrize("done,stages,state", [
    (False, [1, 2], "tutorial_in_progress"),
    (True, [1, 2, 3, 4, 5, 6], "assessment_available"),
])
def test_profile_shows_partial_and_complete_tutorial(audit_api, done, stages, state):
    client, _, headers, db = audit_api
    uid = UUID(client.get("/api/v1/auth/me", headers=headers).json()["id"])
    with Session(db) as session, session.begin():
        session.add(LevelProgress(user_id=uid, state=state, completed_stages=stages, tutorial_completed=done,
                                  tutorial_completed_at=assessment.now() if done else None,
                                  current_stage=None if done else 3))
    profile = response_json(client, PROFILE, headers)
    assert profile["state"] == state and profile["completedStages"] == stages
    assert profile["completedStagesCount"] == len(stages) and profile["totalStages"] == 6
    assert profile["tutorialCompleted"] is done and not profile["graduated"]
    assert profile["xpBalance"] == "0" and profile["bestAssessmentScore"] is None
    assert response_json(client, CODEX, headers)["unlocked"] is False
    assert reward_counts(db, uid) == (1, 0, 0)


def test_exact_failed_then_graduated_profile_and_historical_results(audit_api, audit_content, monkeypatch):
    client, app, headers, db = audit_api
    baseline, baseline_content = audit_content[0]
    near, near_content = audit_content[2]
    uid = unlock(client, headers, db)
    first = grade_fixture(db, uid, near_content, {**near["perfect_submissions"], **TWO_WRONG, "c2_stop": "201.50"})
    first_receipt = finalize(db, uid, first)
    exact_score = "79.99999999999583333333333681"
    assert str(first_receipt.score) == exact_score
    failed = response_json(client, result_path(first), headers)
    assert failed["totalScore"] == failed["xpDelta"] == failed["xpBalance"] == failed["bestScore"] == exact_score
    assert failed["previousBestScore"] == "0" and failed["maxScore"] == "100"
    assert not failed["passed"] and not failed["graduated"] and not failed["codexUnlocked"]
    assert all(item["passed"] for item in failed["criticalChecks"])
    assert failed["retryAvailable"] and failed["questionResults"] is None
    assert failed["rubricVersion"] == near["rubric_version"] and len(failed["feedback"]) == 6
    assert all(isinstance(row["marks"], str) and isinstance(row["maxMarks"], str) for row in failed["skillBreakdown"])
    failed_profile = response_json(client, PROFILE, headers)
    assert failed_profile["bestAssessmentScore"] == failed_profile["xpBalance"] == exact_score
    assert failed_profile["state"] == "assessment_available" and not failed_profile["badgeUnlocked"]
    assert not response_json(client, CODEX, headers)["unlocked"]

    second = grade_fixture(db, uid, baseline_content, baseline["perfect_submissions"], first)
    finalize(db, uid, second)
    graduated = response_json(client, result_path(second), headers)
    assert graduated["passed"] and graduated["graduated"] and graduated["graduatedThisAttempt"]
    assert graduated["badgeUnlocked"] and graduated["badgeUnlockedThisAttempt"]
    assert graduated["codexUnlocked"] and graduated["codexUnlockedThisAttempt"]
    assert graduated["previousBestScore"] == exact_score
    assert graduated["xpDelta"] == "20.00000000000416666666666319"
    codex = response_json(client, CODEX, headers)
    assert codex["unlocked"] and codex["badgeUnlocked"] and codex["unlockedAt"]
    assert not codex["contentAvailable"] and codex["content"] is None and codex["summary"] is None
    with Session(db) as session:
        unlock_row = session.scalar(select(CodexUnlock).where(CodexUnlock.user_id == uid))
        assert codex["unlockedAt"] == unlock_row.created_at.isoformat().replace("+00:00", "Z")

    third = grade_fixture(db, uid, baseline_content, {**baseline["perfect_submissions"], "c3_pos_size": 99}, second)
    finalize(db, uid, third)
    third_result = response_json(client, result_path(third), headers)
    assert third_result["totalScore"] == "90" and third_result["xpDelta"] == "0"
    assert not third_result["passed"] and third_result["graduated"] and not third_result["graduatedThisAttempt"]
    assert {check["id"]: check["passed"] for check in third_result["criticalChecks"]} == {
        "risk_budget_correct": True, "risk_per_unit_correct": True, "max_position_size_correct": False,
    }
    assert third_result["codexUnlocked"] and not third_result["codexUnlockedThisAttempt"]

    def forbidden(*_):
        pytest.fail("A learner view invoked grading or reward finalization")

    monkeypatch.setattr(assessment, "evaluate_pinned", forbidden)
    monkeypatch.setattr(RewardFinalizer, "finalize", forbidden)
    assert response_json(client, result_path(first), headers) == failed
    assert response_json(client, result_path(second), headers) == graduated
    assert response_json(client, CODEX, headers) == codex
    profile = response_json(client, PROFILE, headers)
    assert profile["state"] == "graduated" and profile["bestAssessmentScore"] == "100"
    assert profile["graduated"] and profile["badgeUnlocked"] and profile["tutorialCompleted"]
    assert response_json(client, PROFILE, headers) == profile
    assert reward_counts(db, uid) == (1, 3, 1)
    app.state.learner_publication = LearnerPublication(
        market_foundations=ApprovedCodexContent(summary="Synthetic approved summary", body="Synthetic approved text"),
    )
    published = response_json(client, CODEX, headers)
    assert published["contentAvailable"] and published["content"] == "Synthetic approved text"
    assert published["summary"] == "Synthetic approved summary" and published["unlockedAt"] == codex["unlockedAt"]


def test_final_result_ownership_release_allowlist_and_schema(audit_api, audit_content, auth_setup):
    client, app, headers, db = audit_api
    data, content = audit_content[0]
    owner = unlock(client, headers, db)
    aid = grade_fixture(db, owner, content, data["perfect_submissions"])
    finalize(db, owner, aid)
    with Session(db) as session:
        digest = session.get(AssessmentAttempt, aid).scenario_set_version
    other = auth(auth_setup[2], sub=str(uuid4()))
    assert client.get(result_path(aid), headers=other).status_code == 404
    assert client.get(result_path(uuid4()), headers=headers).json() == client.get(result_path(aid), headers=other).json()
    other_profile = response_json(client, f"{PROFILE}?userId={owner}", other)
    assert other_profile["id"] != str(owner) and other_profile["xpBalance"] == "0"
    assert response_json(client, f"{CODEX}?userId={owner}", other)["unlocked"] is False

    app.state.learner_publication = LearnerPublication(question_results=(
        QuestionResultRelease(blueprint_digest="0" * 64, question_ids={"c1_structure"}),
    ))
    assert response_json(client, result_path(aid), headers)["questionResults"] is None
    app.state.learner_publication = LearnerPublication(question_results=(
        QuestionResultRelease(blueprint_digest=digest, question_ids={"c1_structure", "missing-question"}),
    ))
    released = response_json(client, result_path(aid), headers)
    assert released["questionResults"] == [{
        "questionId": "c1_structure", "skill": "market_structure", "marks": "10",
        "maxMarks": "10", "correct": True, "reasonCode": "EXACT_MATCH",
    }]
    secret_keys = ("answer_key", "grading_config", "scenario_version", "visibleCandles", "reward_outcome",
                   "auth_issuer", "auth_subject", "private-grading", "expected_price", "idempotency_key")
    assert all(key not in str(released) for key in secret_keys)
    schema = client.get("/openapi.json").json()
    for path in (PROFILE, CODEX, result_path("{attempt_id}")):
        assert schema["paths"][path]["get"]["security"]
    result_schema = schema["components"]["schemas"]["AssessmentResultView"]
    assert result_schema["properties"]["totalScore"]["type"] == "string"
    assert all(key not in str(result_schema) for key in secret_keys)


def test_incomplete_and_evaluated_result_withheld_until_finalization(audit_api, audit_content, monkeypatch):
    client, _, headers, db = audit_api
    data, _ = audit_content[0]
    uid = unlock(client, headers, db)
    initial = start(client, headers)
    path = result_path(initial["attemptId"])
    assert client.get(path, headers=headers).status_code == 409
    submitted = finish(client, headers, initial, data["perfect_submissions"])
    assert client.get(path, headers=headers).status_code == 409

    def unavailable(*_):
        raise RuntimeError("Synthetic reward failure")

    with monkeypatch.context() as temporary:
        temporary.setattr(RewardFinalizer, "finalize", unavailable)
        assert send(client, headers, submitted, "evaluate", {"position": submitted["position"]}).status_code == 503
    pending = client.get(f"{BASE}/attempts/current", headers=headers).json()
    assert pending["status"] == "evaluated" and pending["rewardsPending"]
    response = client.get(path, headers=headers)
    assert response.status_code == 409 and response.json() == {"detail": "Final assessment result is unavailable"}
    assert reward_counts(db, uid) == (1, 0, 0)
    assert send(client, headers, pending, "evaluate", {"position": pending["position"]}).json()["status"] == "completed"
    assert response_json(client, path, headers)["totalScore"] == "100"


def test_invalidated_attempt_result_is_withheld(audit_api, monkeypatch):
    client, app, headers, db = audit_api
    uid = unlock(client, headers, db)
    submitted = start_ungradable(client, app, headers, db, monkeypatch)
    response = send(client, headers, submitted, "evaluate", {"position": submitted["position"]})
    assert response.json()["status"] == "invalidated"
    result = client.get(result_path(submitted["attemptId"]), headers=headers)
    assert result.status_code == 409 and result.json() == {"detail": "Final assessment result is unavailable"}
    assert reward_counts(db, uid) == (1, 0, 0)
