"""Synthetic tutorial fixtures, kept entirely inside isolated PostgreSQL tests."""

from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.replay import ReplayWriteLimit
from app.auth import CurrentUser
from app.main import create_app
from app.models import LevelProgress, ReplaySession, Submission, UserProfile
from app.schemas.replay import AnswerField, CheckpointAnswer, ReplayAction
from app.services.replay import ReplayError, ReplayService
from app.services.scenarios import ScenarioCatalog
from app.services.tutorial_content import Checkpoint, Evaluation, TutorialContent, TutorialLibrary, TutorialStage
from conftest import isolated_storage_engine
from test_auth import auth_setup  # pytest fixture
from test_scenario_catalog import candle, import_draft, payload, publish

BASE = "/api/v1/level1/tutorial"


def fixture_content(db):
    catalog = ScenarioCatalog(db)
    first = publish(catalog, import_draft(catalog))
    second = publish(catalog, import_draft(catalog, payload=payload(candle())))
    stages = []
    for number in range(1, 7):
        stage_id = f"fixture-{number}"
        stage = TutorialStage(
            number=number, scenario_version_id=first.version_id if number == 1 else second.version_id,
            explanation=f"synthetic explanation {number}", initial_reveal_through=0,
            checkpoints=(Checkpoint(id=stage_id, prompt=f"synthetic prompt {number}", completion="correct",
                                    answer_fields=(AnswerField(name="decision", kind="number"),),
                                    reveal_through=1 if number == 1 else None),
                         Checkpoint(id=f"fixture-ack-{number}", prompt="synthetic acknowledgement",
                                    completion="acknowledge")),
        )
        stages.append(stage)
    return TutorialContent(stages=tuple(stages)), first


class FixtureEvaluator:
    def __init__(self, *, correct=True, can_complete=True):
        self.calls = []
        self.lock = Lock()
        self.correct, self.can_complete = correct, can_complete

    def evaluate(self, context, answer):
        with self.lock:
            self.calls.append((context, answer))
        return Evaluation(correct=self.correct, can_complete=self.can_complete, feedback_code="test-result",
                          public_feedback="Synthetic feedback", validation_codes=("private-validation",))


def action(state, **extra):
    return {"position": state["position"], "checkpointId": state["promptId"], **extra}


def answer(state, **extra):
    return action(state, **{"idempotencyKey": str(uuid4()), "answer": {"decision": 7}, **extra})


@pytest.fixture(scope="module")
def replay_storage_engine():
    # Replay API/concurrency tests commit fixtures; keep them out of catalog tests' schema.
    with isolated_storage_engine() as storage:
        yield storage


@pytest.fixture
def replay_api(auth_setup, replay_storage_engine):
    settings, verifier, token, *_ = auth_setup
    engine, _ = replay_storage_engine
    with Session(engine) as session, session.begin():
        content, first = fixture_content(session)
    evaluator = FixtureEvaluator()
    app = create_app(settings, tutorial_library=TutorialLibrary(content), checkpoint_evaluator=evaluator)
    app.state.token_verifier = verifier
    with TestClient(app, raise_server_exceptions=True) as client:
        app.state.session_factory = sessionmaker(engine)
        yield client, app, engine, evaluator, token, content, first


def headers(token, **claims):
    return {"Authorization": "Bearer " + token(**claims)}


def started(client, auth):
    response = client.post(f"{BASE}/replay/start", headers=auth, json={})
    assert response.status_code == 200, response.json()
    return response.json()


def send(client, auth, state, verb, body):
    return client.post(f"{BASE}/replay/{state['sessionId']}/{verb}", headers=auth, json=body)


def test_replay_start_resume_persistence_and_private_projection(replay_api):
    client, app, engine, _, token, content, first = replay_api
    auth = headers(token)
    assert client.get(BASE, headers=auth).status_code == 404
    assert client.post(f"{BASE}/start", headers=auth).json()["state"] == "tutorial_in_progress"
    state = started(client, auth)
    assert state["stageNumber"] == 1 and state["checkpointIndex"] == 0
    assert state["promptId"] == "fixture-1" and state["allowedActions"] == ["submit"]
    assert len(state["visibleCandles"]) == 1
    assert set(state["visibleCandles"][0]) == {"timestamp", "open", "high", "low", "close", "volume"}
    assert "private-answer" not in str(state) and "private-grading" not in str(state)
    assert "synthetic prompt 2" not in str(state)
    with Session(engine) as session, session.begin():
        catalog = ScenarioCatalog(session)
        newer = publish(catalog, import_draft(catalog, first.scenario_id))
        row = session.get(ReplaySession, UUID(state["sessionId"]))
        assert row.content_version == content.version and row.scenario_version_id == first.version_id
    new_stage = content.stages[0].model_copy(update={"scenario_version_id": newer.version_id})
    new_content = TutorialContent(stages=(new_stage, *content.stages[1:]))
    app.state.tutorial_library = TutorialLibrary(new_content, (content,))
    assert started(client, auth) == client.get(BASE, headers=auth).json() == state
    app.state.tutorial_library = TutorialLibrary(new_content)
    response = client.get(BASE, headers=auth)
    assert response.status_code == 503
    assert response.json()["detail"] == "Approved tutorial replay content unavailable"


def test_unavailable_content_does_not_start_progress_or_create_replay(replay_api):
    client, app, engine, _, token, _, _ = replay_api
    app.state.tutorial_library = TutorialLibrary()
    auth = headers(token)
    assert client.post(f"{BASE}/replay/start", headers=auth).status_code == 503
    assert client.get(BASE, headers=auth).status_code == 404
    assert client.get("/api/v1/level1/progression", headers=auth).json()["state"] == "not_started"
    with Session(engine) as session:
        user = UUID(client.get("/api/v1/auth/me", headers=auth).json()["id"])
        assert session.scalar(select(ReplaySession.id).where(ReplaySession.user_id == user)) is None


def test_manifest_rejects_bad_stage_order_and_unapproved_binding(replay_api):
    client, app, engine, _, token, content, _ = replay_api
    with pytest.raises(ValidationError):
        TutorialContent(stages=tuple(reversed(content.stages)))
    with Session(engine) as session, session.begin():
        unpublished = import_draft(ScenarioCatalog(session))
    stage = content.stages[0].model_copy(update={"scenario_version_id": unpublished.version_id})
    new_content = TutorialContent(stages=(stage, *content.stages[1:]))
    app.state.tutorial_library = TutorialLibrary(new_content)
    auth = headers(token)
    assert client.post(f"{BASE}/replay/start", headers=auth).status_code == 503
    assert client.get(BASE, headers=auth).status_code == 404


def test_prediction_reveal_advance_and_idempotent_retry(replay_api):
    client, _, _, evaluator, token, _, _ = replay_api
    auth = headers(token)
    state = started(client, auth)
    assert send(client, auth, state, "advance", action(state)).status_code == 409
    request = answer(state)
    response = send(client, auth, state, "submit", request)
    assert response.status_code == 200, response.json()
    submitted = response.json()
    assert len(submitted["visibleCandles"]) == 1 and submitted["allowedActions"] == ["advance"]
    assert "private-validation" not in str(submitted)
    context, _ = evaluator.calls[0]
    assert len(context.visible_candles) == 1 and context.answer_key["test_only"] == "private-answer"
    assert send(client, auth, state, "submit", request).json() == submitted
    assert send(client, auth, state, "submit", {**request, "answer": {"decision": 8}}).status_code == 409
    assert send(client, auth, state, "submit", answer(state)).status_code == 409
    assert send(client, auth, state, "advance", action(state)).status_code == 409
    advance_request = action(submitted)
    revealed = send(client, auth, submitted, "advance", advance_request).json()
    assert len(revealed["visibleCandles"]) == 2 and revealed["checkpointIndex"] == 0
    assert send(client, auth, submitted, "advance", advance_request).status_code == 409
    opened = send(client, auth, revealed, "advance", action(revealed)).json()
    assert opened["checkpointIndex"] == 1 and opened["stageNumber"] == 1
    assert send(client, auth, opened, "submit", answer(opened)).status_code == 409
    assert send(client, auth, state, "submit", request).json() == opened
    assert len(evaluator.calls) == 1


@pytest.mark.parametrize("answer_value", [True, "8", 1e30, None, [1], {"extra": 1}])
def test_bad_answers_cannot_be_processed(replay_api, answer_value):
    client, _, _, evaluator, token, _, _ = replay_api
    auth = headers(token)
    state = started(client, auth)
    bad = answer(state, answer={"decision": answer_value})
    assert send(client, auth, state, "submit", bad).status_code == 422
    assert evaluator.calls == [] and client.get(BASE, headers=auth).json() == state


def test_rejects_arbitrary_position_controls_oversize_and_future_checkpoint(replay_api):
    client, _, _, evaluator, token, _, _ = replay_api
    auth = headers(token)
    assert client.post(f"{BASE}/replay/start", headers=auth, json={"scenarioVersionId": str(uuid4())}).status_code == 422
    state = started(client, auth)
    assert send(client, auth, state, "advance", action(state, revealedCandleIndex=99)).status_code == 422
    assert send(client, auth, state, "submit", answer(state, checkpointId="fixture-2")).status_code == 409
    large = client.post(f"{BASE}/replay/{state['sessionId']}/submit", headers=auth, content=b"x" * 8193)
    assert large.status_code == 413
    raw = client.post(f"{BASE}/replay/{state['sessionId']}/submit", headers={**auth, "Content-Type": "application/json"},
                      content=b'{"answer": {"decision":NaN}, "untrusted":"private-marker"}')
    assert raw.status_code == 422 and "private-marker" not in raw.text
    assert evaluator.calls == []


@pytest.mark.parametrize("correct,can_complete", [(False, True), (True, False), (False, False)])
def test_failing_evaluations_persist_but_do_not_unlock_reveal(replay_api, correct, can_complete):
    client, app, _, _, token, _, _ = replay_api
    app.state.checkpoint_evaluator = FixtureEvaluator(correct=correct, can_complete=can_complete)
    auth = headers(token)
    state = started(client, auth)
    response = send(client, auth, state, "submit", answer(state))
    assert response.status_code == 200
    saved = response.json()
    assert saved["submitted"] and saved["allowedActions"] == []
    assert send(client, auth, saved, "advance", action(saved)).status_code == 409
    assert send(client, auth, saved, "submit", answer(saved)).status_code == 409
    assert len(saved["visibleCandles"]) == 1


def test_evaluator_unavailable_or_failure_does_not_save_or_advance(replay_api):
    client, app, _, evaluator, token, _, _ = replay_api
    auth = headers(token)
    state = started(client, auth)
    request = answer(state)
    app.state.checkpoint_evaluator = None
    assert send(client, auth, state, "submit", request).status_code == 503

    class BrokenEvaluator:
        def evaluate(self, *_):
            raise RuntimeError("secret failure detail")

    app.state.checkpoint_evaluator = BrokenEvaluator()
    error = send(client, auth, state, "submit", request)
    assert error.status_code == 503 and "secret failure detail" not in error.text
    assert client.get(BASE, headers=auth).json() == state
    app.state.checkpoint_evaluator = evaluator
    assert send(client, auth, state, "submit", request).status_code == 200


def test_all_six_stages_atomically_unlock_only_at_end(replay_api):
    client, _, _, evaluator, token, _, _ = replay_api
    auth = headers(token)
    state = started(client, auth)
    for stage in range(1, 7):
        assert state["stageNumber"] == stage and state["checkpointIndex"] == 0
        assert state["progression"]["completedStages"] == list(range(1, stage))
        assert not state["progression"]["assessmentEligible"]
        state = send(client, auth, state, "submit", answer(state)).json()
        if stage == 1:
            state = send(client, auth, state, "advance", action(state)).json()
        state = send(client, auth, state, "advance", action(state)).json()
        before_finish = state
        state = send(client, auth, state, "advance", action(state)).json()
        assert send(client, auth, before_finish, "advance", action(before_finish)).status_code == 409
    assert state["completed"] and state["status"] == "completed" and state["allowedActions"] == []
    assert state["progression"]["assessmentEligible"] and state["progression"]["completedStagesCount"] == 6
    assert started(client, auth) == state == client.get(BASE, headers=auth).json()
    assert len(evaluator.calls) == 6


def test_owner_isolation_authentication_and_openapi(replay_api):
    client, _, _, _, token, _, _ = replay_api
    auth = headers(token)
    other = headers(token, sub=str(uuid4()))
    state = started(client, auth)
    assert client.get(BASE).status_code == 401
    assert client.post(f"{BASE}/replay/start").status_code == 401
    assert send(client, {}, state, "advance", action(state)).status_code == 401
    assert send(client, {}, state, "submit", answer(state)).status_code == 401
    assert client.get(BASE, headers=other).status_code == 404
    assert send(client, other, state, "advance", action(state)).status_code == 404
    assert send(client, other, state, "submit", answer(state)).status_code == 404
    assert client.get(BASE, headers=auth).json() == state
    assert client.get("/api/v1/auth/me", headers=auth).status_code == 200
    assert client.get("/health").status_code == client.get("/health/db").status_code == 200
    schema = client.get("/openapi.json").json()
    assert schema["paths"][BASE]["get"]["security"]
    assert not any("complete" in path for path in schema["paths"])
    assert all(secret not in str(schema) for secret in ("answer_key", "grading_config", "private-answer"))


def test_write_throttle_is_per_user(replay_api):
    client, app, _, _, token, _, _ = replay_api
    app.state.replay_write_limit = ReplayWriteLimit(requests=1)
    auth = headers(token)
    state = started(client, auth)
    blocked = send(client, auth, state, "submit", answer(state))
    assert blocked.status_code == 429 and blocked.headers["Retry-After"] == "10"
    assert started(client, headers(token, sub=str(uuid4()))) != state
    assert client.get(BASE, headers=auth).json() == state


def test_concurrent_start_submission_and_reveal(replay_api):
    _, _, engine, evaluator, _, content, _ = replay_api
    with Session(engine) as session, session.begin():
        profile = UserProfile()
        session.add(profile)
        session.flush()
        user = CurrentUser(profile.id)

    def run(operation, *args):
        try:
            with Session(engine) as session, session.begin():
                return operation(ReplayService(session, user, TutorialLibrary(content), evaluator), *args)
        except ReplayError as exc:
            return exc.status

    with ThreadPoolExecutor(max_workers=3) as threads:
        states = list(threads.map(lambda _: run(ReplayService.start), range(3)))
        assert len({state.sessionId for state in states}) == 1
        first = states[0]
        original = CheckpointAnswer(**answer(first.model_dump()))
        # Two delivery attempts for the same request and a competing different key.
        different = CheckpointAnswer(**answer(first.model_dump()))
        responses = list(threads.map(lambda req: run(ReplayService.submit, first.sessionId, req),
                                     (original, original, different)))
        assert len(evaluator.calls) == 1 and 409 in responses
        saved = next(item for item in responses if item != 409)
        command = ReplayAction(**action(saved.model_dump()))
        advances = list(threads.map(lambda _: run(ReplayService.advance, saved.sessionId, command), range(3)))
        assert advances.count(409) == 2
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(ReplaySession).where(ReplaySession.user_id == user.id)) == 1
        assert session.scalar(select(func.count()).select_from(Submission).where(Submission.user_id == user.id)) == 1
        assert session.get(ReplaySession, first.sessionId).revealed_candle_index == 1


def test_stage_transition_rolls_back_replay_and_progress(replay_api):
    client, _, engine, evaluator, token, content, _ = replay_api
    auth = headers(token)
    state = started(client, auth)
    state = send(client, auth, state, "submit", answer(state)).json()
    for _ in range(2):
        state = send(client, auth, state, "advance", action(state)).json()
    user = CurrentUser(UUID(client.get("/api/v1/auth/me", headers=auth).json()["id"]))
    with pytest.raises(RuntimeError), Session(engine) as session, session.begin():
        service = ReplayService(session, user, TutorialLibrary(content), evaluator)
        after = service.advance(UUID(state["sessionId"]), ReplayAction(**action(state)))
        assert after.stageNumber == 2 and after.progression.completedStages == [1]
        raise RuntimeError("synthetic transaction failure")
    assert client.get(BASE, headers=auth).json() == state
    with Session(engine) as session:
        record = session.scalar(select(LevelProgress).where(LevelProgress.user_id == user.id))
        assert record.completed_stages == []


def test_stage_completion_rechecks_earlier_evaluations(replay_api):
    client, _, engine, _, token, _, _ = replay_api
    auth = headers(token)
    state = started(client, auth)
    state = send(client, auth, state, "submit", answer(state)).json()
    for _ in range(2):
        state = send(client, auth, state, "advance", action(state)).json()
    with Session(engine) as session, session.begin():
        record = session.scalar(select(Submission).where(Submission.replay_session_id == UUID(state["sessionId"])))
        record.evaluation_result = Evaluation(correct=False, can_complete=False).model_dump(mode="json")
    assert send(client, auth, state, "advance", action(state)).status_code == 409
    assert client.get(BASE, headers=auth).json()["progression"]["completedStages"] == []
