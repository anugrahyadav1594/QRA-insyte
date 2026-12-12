"""Only synthetic fixtures are installed, and only into a temporary PostgreSQL schema."""

import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.auth import CurrentUser
from app.main import create_app
from app.models import AssessmentAttempt, AttemptCase, LevelProgress, Submission
from app.services import assessment as engine
from app.services.assessment_content import (
    EVALUATOR_VERSION, AssessmentContent, CaseContent, CaseSlot, PinnedBlueprint, Question,
)
from app.services.scenarios import ScenarioCatalog, ScenarioUse
from conftest import isolated_storage_engine
from test_auth import auth_setup
from test_scenario_catalog import import_draft, publish

BASE = "/api/v1/level1/assessment"


@pytest.fixture(scope="module")
def assessment_storage():
    with isolated_storage_engine() as storage:
        yield storage[0]


def reference():
    return json.loads((Path(__file__).parent / "analytics/fixtures/three_case_reference_fixture.json").read_text())


def install(session, data, *, variants=False):
    catalog = ScenarioCatalog(session)
    slots = []
    for order, config in enumerate(data["blueprint"]["cases"]):
        config = {**config, "timeframe": "1m", "atr_timeframe": "1m"}
        questions = []
        for index, row in enumerate(config["questions"]):
            choices = row.get("accepted_values") or tuple(row.get("checklist_items", {}))
            questions.append(Question(
                id=row["question_id"], prompt="Synthetic assessment prompt", answer_format=row["question_type"],
                answer_options=tuple(choices), skill=row["skill_dimension"], marks=row["max_marks"],
                hint=f"Synthetic hint {order}-{index}", reveal_through=1 if index == 0 else None,
                critical=row.get("critical_check") or row.get("metric"),
            ))
        case_variants = []
        for _ in range(2 if variants else 1):
            draft = publish(catalog, import_draft(catalog, grading_config={
                "assessment_case": config,
                "assessment_precision": {"tick_size": config["minimum_tick"], "currency": "USD",
                                         "currency_decimals": 2, "risk_per_unit_increment": "0.01"},
            }), ScenarioUse.ASSESSMENT)
            case_variants.append(CaseContent(scenario_id=draft.scenario_id, scenario_version_id=draft.version_id,
                                             initial_reveal_through=0, questions=tuple(questions)))
        slots.append(CaseSlot(variants=tuple(case_variants)))
    return AssessmentContent(evaluator_version=EVALUATOR_VERSION, rubric_version=data["rubric_version"], slots=tuple(slots))


@pytest.fixture
def assessment_api(assessment_storage, auth_setup):
    db = assessment_storage
    settings, verifier, token, *_ = auth_setup
    data = reference()
    data["blueprint"]["cases"][1]["questions"][2]["max_deviation"] = "1.70"
    with Session(db) as session, session.begin():
        content = install(session, data)
    app = create_app(settings, assessment_content=content)
    app.state.token_verifier = verifier
    with TestClient(app) as client:
        app.state.session_factory = sessionmaker(db)
        yield client, app, token, db, data


def auth(token, **claims):
    return {"Authorization": f"Bearer {token(**claims)}"}


def unlock(client, headers, db, *, graduated=False):
    user_id = UUID(client.get("/api/v1/auth/me", headers=headers).json()["id"])
    with Session(db) as session, session.begin():
        progress = LevelProgress(user_id=user_id, state="graduated" if graduated else "assessment_available",
                                 completed_stages=[1, 2, 3, 4, 5, 6], tutorial_completed=True,
                                 tutorial_completed_at=engine.now(), graduated=graduated,
                                 graduated_at=engine.now() if graduated else None)
        session.add(progress)
    return user_id


def start(client, headers, **fields):
    response = client.post(f"{BASE}/attempts", headers=headers, json=fields)
    assert response.status_code == 200, response.json()
    return response.json()


def command(state, **fields):
    return {"position": state["position"], "questionId": state["questionId"], **fields}


def send(client, headers, state, verb, body):
    return client.post(f"{BASE}/attempts/{state['attemptId']}/{verb}", headers=headers, json=body)


def move(client, headers, state, verb, body):
    response = send(client, headers, state, verb, body)
    assert response.status_code == 200, response.json()
    return response.json()


def finish(client, headers, state, answers):
    while state["status"] == "in_progress":
        if not state["submitted"]:
            state = move(client, headers, state, "questions",
                         command(state, idempotencyKey=str(uuid4()), answer=answers[state["questionId"]]))
        else:
            state = move(client, headers, state, "advance", command(state))
    return state


def test_full_flow_with_actual_evaluator_and_reward_boundary(assessment_api):
    client, app, token, db, data = assessment_api
    headers = auth(token)
    user = unlock(client, headers, db)
    assert client.get(f"{BASE}/entry", headers=headers).json()["assessmentEligible"]
    state = start(client, headers)
    attempt_id = UUID(state["attemptId"])
    assert start(client, headers) == state
    assert client.get(f"{BASE}/attempts/current", headers=headers).json() == state
    assert state["caseIndex"] == 0 and len(state["visibleCandles"]) == 1
    assert send(client, headers, state, "advance", command(state)).status_code == 409
    assert send(client, headers, state, "evaluate", {"position": state["position"]}).status_code == 409
    hint = command(state, idempotencyKey=str(uuid4()))
    hinted = move(client, headers, state, "hint", hint)
    assert hinted["hintsRemaining"] == 2
    assert move(client, headers, state, "hint", hint) == hinted
    answer = command(hinted, idempotencyKey=str(uuid4()), answer=data["perfect_submissions"][state["questionId"]])
    saved = move(client, headers, hinted, "questions", answer)
    assert saved["submitted"] and len(saved["visibleCandles"]) == 1
    assert move(client, headers, saved, "questions", answer) == saved
    assert send(client, headers, saved, "questions", {**answer, "answer": "different"}).status_code == 409
    app.state.assessment_content = None
    revealed = move(client, headers, saved, "advance", command(saved))
    assert len(revealed["visibleCandles"]) == 2
    assert send(client, headers, saved, "advance", command(saved)).status_code == 409
    assert client.get(f"{BASE}/attempts/{attempt_id}", headers=headers).json() == revealed
    submitted = finish(client, headers, revealed, data["perfect_submissions"])
    assert submitted["status"] == "submitted"
    with Session(db) as session:
        attempt = session.get(AssessmentAttempt, attempt_id)
        assert attempt.result is None and attempt.total_score is None
        assert len(attempt.cases) == 3 and all(row.status == "submitted" for row in attempt.cases)
        rows = session.scalars(select(Submission).where(Submission.attempt_id == attempt_id)).all()
        assert len(rows) == len(data["perfect_submissions"]) and all(row.evaluation_result is None for row in rows)
    evaluate = {"position": submitted["position"]}
    result = move(client, headers, submitted, "evaluate", evaluate)
    assert result["rewardsPending"] and result["status"] == "evaluated"
    assert move(client, headers, submitted, "evaluate", evaluate) == result == start(client, headers)
    assert all(key not in json.dumps(result) for key in ("score", "answer_key", "risk_budget", "grading", "correct"))
    with Session(db) as session, session.begin():
        service = engine.AssessmentService(session, CurrentUser(user), None)
        progress, attempt, graded = service.for_reward_finalization(attempt_id)
        assert progress.state == "assessment_in_progress" and not progress.graduated
        assert attempt.result["rubric_version"] == data["rubric_version"]
        assert attempt.total_score == graded.score == Decimal("100")
        assert all(graded.critical_flags.model_dump().values()) and attempt.passed
        assert set(graded.skill_scores) == set(graded.skill_feedback)
        assert attempt.hints_used == 1
    with Session(db) as session:
        with pytest.raises(IntegrityError), session.begin_nested():
            session.execute(update(AssessmentAttempt).where(AssessmentAttempt.id == attempt_id).values(blueprint={}))


def test_locked_missing_content_and_owner_guards(assessment_api):
    client, app, token, db, _ = assessment_api
    headers = auth(token)
    assert client.post(f"{BASE}/attempts").status_code == 401
    assert client.post(f"{BASE}/attempts", headers=headers).status_code == 409
    user = unlock(client, headers, db)
    content = app.state.assessment_content
    app.state.assessment_content = None
    assert client.post(f"{BASE}/attempts", headers=headers).status_code == 503
    with Session(db) as session:
        assert session.scalar(select(func.count()).select_from(AssessmentAttempt)
                              .where(AssessmentAttempt.user_id == user)) == 0
    app.state.assessment_content = content
    state = start(client, headers)
    other = auth(token, sub=str(uuid4()))
    assert client.get(f"{BASE}/attempts/{state['attemptId']}", headers=other).status_code == 404
    assert send(client, other, state, "questions", command(state, idempotencyKey=str(uuid4()), answer="x")).status_code == 404
    assert send(client, headers, state, "questions", command(state, questionId="future", idempotencyKey=str(uuid4()), answer="x")).status_code == 409
    assert send(client, headers, state, "questions", command(state, idempotencyKey=str(uuid4()), answer="invalid")).status_code == 422
    assert send(client, headers, state, "advance", command(state, revealedCandleIndex=50)).status_code == 422


def test_concurrent_start_question_and_hint_limit(assessment_api):
    client, _, token, db, data = assessment_api
    headers = auth(token)
    user = unlock(client, headers, db)
    with ThreadPoolExecutor(max_workers=3) as pool:
        states = list(pool.map(lambda _: start(client, headers), range(3)))
        assert len({s["attemptId"] for s in states}) == 1
        state = states[0]
        for i in range(3):
            hint = command(state, idempotencyKey=str(uuid4()))
            competing_hint = command(state, idempotencyKey=str(uuid4()))
            replies = list(pool.map(lambda message: send(client, headers, state, "hint", message),
                                    [hint, hint, competing_hint]))
            accepted = [reply.json() for reply in replies if reply.status_code == 200]
            assert accepted and all(reply["hintsRemaining"] == 2 - i for reply in accepted)
            assert sorted(reply.status_code for reply in replies) in ([200, 200, 409], [200, 409, 409])
            state = accepted[0]
            answer = command(state, idempotencyKey=str(uuid4()), answer=data["perfect_submissions"][state["questionId"]])
            original = state
            replies = list(pool.map(lambda _: send(client, headers, original, "questions", answer), range(3)))
            assert all(reply.status_code == 200 for reply in replies)
            state = replies[0].json()
            state = move(client, headers, state, "advance", command(state))
            if i == 0:
                state = move(client, headers, state, "advance", command(state))
        assert send(client, headers, state, "hint", command(state, idempotencyKey=str(uuid4()))).status_code == 409
    with Session(db) as session:
        row = session.scalar(select(AssessmentAttempt).where(AssessmentAttempt.user_id == user))
        assert row.hints_used == len(row.hint_receipts) == 3
        assert session.scalar(select(func.count()).select_from(Submission).where(Submission.attempt_id == row.id)) == 3


def test_evaluation_failure_invalid_result_and_exact_score(assessment_api, monkeypatch):
    client, _, token, db, data = assessment_api
    headers = auth(token)
    unlock(client, headers, db)
    answers = {**data["perfect_submissions"], "c2_stop": "201.90"}
    submitted = finish(client, headers, start(client, headers), answers)
    evaluator = engine.evaluate_pinned

    def broken(*_):
        raise RuntimeError("private-answer-data")

    monkeypatch.setattr(engine, "evaluate_pinned", broken)
    position = {"position": submitted["position"]}
    response = send(client, headers, submitted, "evaluate", position)
    assert response.status_code == 503 and "private-answer-data" not in response.text
    monkeypatch.setattr(engine, "evaluate_pinned", lambda *args: evaluator(*args).model_copy(update={"score": Decimal(80)}))
    assert send(client, headers, submitted, "evaluate", position).status_code == 503
    assert client.get(f"{BASE}/attempts/current", headers=headers).json() == submitted
    monkeypatch.setattr(engine, "evaluate_pinned", evaluator)
    move(client, headers, submitted, "evaluate", position)
    with Session(db) as session:
        attempt = session.get(AssessmentAttempt, UUID(submitted["attemptId"]))
        assert attempt.total_score == Decimal(attempt.result["score"])
        assert attempt.total_score != attempt.total_score.quantize(Decimal("0.01"))


def test_slot_selection_and_explicit_retry_fallback(assessment_api):
    client, app, token, db, data = assessment_api
    headers = auth(token)
    user = unlock(client, headers, db, graduated=True)
    with Session(db) as session, session.begin():
        app.state.assessment_content = install(session, data, variants=True)
    content = app.state.assessment_content
    first = finish(client, headers, start(client, headers), data["perfect_submissions"])
    move(client, headers, first, "evaluate", {"position": first["position"]})
    last_id = UUID(first["attemptId"])
    with Session(db) as session, session.begin():
        # Simulate a future reward service marking an evaluated attempt complete.
        previous = session.get(AssessmentAttempt, last_id)
        used = {case.scenario_id for case in previous.cases}
        previous.status, previous.completed_at = "completed", engine.now()
    assert client.post(f"{BASE}/attempts", headers=headers).status_code == 409
    with Session(db) as session, session.begin():
        service = engine.AssessmentService(session, CurrentUser(user), content)
        selected = service._select(frozenset(used))
        assert used.isdisjoint(case.scenario_id for case in selected.cases)
    restricted = tuple(CaseSlot(variants=(slot.variants[0],)) for slot in content.slots)
    app.state.assessment_content = content.model_copy(update={"slots": restricted})
    assert client.post(f"{BASE}/attempts", headers=headers, json={"retryFromAttemptId": str(last_id)}).status_code == 503
    app.state.assessment_content = content.model_copy(update={"slots": restricted, "reuse_reason": "approved test fallback"})
    replay = start(client, headers, retryFromAttemptId=str(last_id))
    with Session(db) as session:
        retry = session.get(AssessmentAttempt, UUID(replay["attemptId"]))
        assert retry.id != last_id and len(retry.cases) == 3
        assert {case.scenario_id for case in retry.cases} == used
        assert all(case.reused and case.reuse_reason == "approved test fallback" for case in retry.cases)
        assert session.scalar(select(LevelProgress.graduated).where(LevelProgress.user_id == user))


def test_blueprint_invalid_skill_total_and_unapproved_scenario(assessment_api):
    client, app, token, db, _ = assessment_api
    headers = auth(token)
    unlock(client, headers, db)
    content = app.state.assessment_content
    cases = tuple(slot.variants[0] for slot in content.slots)
    changed = cases[0].model_copy(update={"questions": (cases[0].questions[0].model_copy(update={"marks": Decimal("1")}), *cases[0].questions[1:])})
    with pytest.raises(ValueError, match="skill weights"):
        PinnedBlueprint(rubric_version=content.rubric_version, evaluator_version=EVALUATOR_VERSION, cases=(changed, *cases[1:]))
    with Session(db) as session, session.begin():
        catalog = ScenarioCatalog(session)
        tutorial = publish(catalog, import_draft(catalog, grading_config=None, answer_key=None), ScenarioUse.TUTORIAL)
    invalid = cases[0].model_copy(update={"scenario_id": tutorial.scenario_id, "scenario_version_id": tutorial.version_id})
    app.state.assessment_content = content.model_copy(update={"slots": (CaseSlot(variants=(invalid,)), *content.slots[1:])})
    assert client.post(f"{BASE}/attempts", headers=headers).status_code == 503
    assert client.get("/health", headers=headers).status_code == client.get("/health/db", headers=headers).status_code == 200
    schema = client.get("/openapi.json").json()
    assert schema["paths"][f"{BASE}/attempts/{{attempt_id}}/evaluate"]["post"]["security"]
    assert "grading_config" not in json.dumps(schema)
