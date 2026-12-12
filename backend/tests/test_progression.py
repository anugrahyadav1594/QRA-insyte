from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app import repositories
from app.main import create_app
from app.models import LevelProgress, UserProfile
from app.services.progression import (
    ALL_STAGES, ProgressionConflict, ProgressionService,
    State, assessment_is_eligible, validate_transition,
)
from test_auth import auth_setup


@pytest.fixture
def learner(db):
    user = UserProfile()
    repositories.store(db, user)
    return user


def finish_tutorial(service):
    service.start_or_resume()
    for stage in ALL_STAGES:
        service.complete_verified_stage(stage)
    return service.get_or_initialize()


def test_initial_progress_and_repeated_initialization(db, learner):
    service = ProgressionService(db, learner.id)
    progress = service.get_or_initialize()
    snapshot = service.snapshot(progress)
    assert snapshot.state == "not_started"
    assert snapshot.levelId == 1
    assert snapshot.currentStage == 1
    assert snapshot.completedStages == []
    assert snapshot.completedStagesCount == 0
    assert snapshot.totalStages == 6
    assert not snapshot.tutorialCompleted
    assert not snapshot.assessmentEligible
    assert snapshot.assessmentLockReason == "tutorial_incomplete"
    assert not snapshot.graduated
    assert snapshot.bestScore is None
    assert snapshot.xpBalance == 0
    assert snapshot.estimatedDurationMinutes == 24
    assert len(snapshot.stages) == 6
    assert snapshot.stages[0].status == "current"
    assert all(stage.status == "locked" for stage in snapshot.stages[1:])
    assert service.get_or_initialize().id == progress.id
    assert db.scalar(select(func.count()).select_from(LevelProgress).where(LevelProgress.user_id == learner.id)) == 1


def test_start_resume_and_duplicate_completion(db, learner):
    service = ProgressionService(db, learner.id)
    progress = service.start_or_resume()
    assert progress.state == State.TUTORIAL_IN_PROGRESS
    assert progress.completed_stages == []
    service.complete_verified_stage(1)
    service.complete_verified_stage(2)
    timestamp = progress.updated_at
    resumed = service.start_or_resume()
    assert resumed.current_stage == 3
    assert resumed.completed_stages == [1, 2]
    assert resumed.updated_at == timestamp
    service.complete_verified_stage(1)
    service.complete_verified_stage(2)
    assert progress.completed_stages == [1, 2]
    assert progress.current_stage == 3


@pytest.mark.parametrize("stage", [0, 7, -1, "1", True, None])
def test_invalid_stage_values(db, learner, stage):
    service = ProgressionService(db, learner.id)
    service.start_or_resume()
    with pytest.raises(ProgressionConflict):
        service.complete_verified_stage(stage)
    assert service.get_or_initialize().completed_stages == []


def test_completion_requires_start_and_sequential_order(db, learner):
    service = ProgressionService(db, learner.id)
    with pytest.raises(ProgressionConflict):
        service.complete_verified_stage(1)
    service.start_or_resume()
    with pytest.raises(ProgressionConflict):
        service.complete_verified_stage(2)
    service.complete_verified_stage(1)
    with pytest.raises(ProgressionConflict):
        service.complete_verified_stage(3)
    assert service.get_or_initialize().completed_stages == [1]


def test_six_stage_gate_and_completion_timestamp(db, learner):
    service = ProgressionService(db, learner.id)
    service.start_or_resume()
    for stage in ALL_STAGES[:-1]:
        progress = service.complete_verified_stage(stage)
        assert not assessment_is_eligible(progress)
        assert not progress.tutorial_completed
        assert progress.current_stage == stage + 1
    assert progress.completed_stages == [1, 2, 3, 4, 5]
    progress = service.complete_verified_stage(6)
    assert progress.state == State.ASSESSMENT_AVAILABLE
    assert progress.tutorial_completed
    assert progress.tutorial_completed_at.tzinfo is not None
    assert progress.current_stage is None
    assert assessment_is_eligible(progress)
    timestamp = progress.tutorial_completed_at
    service.complete_verified_stage(6)
    service.start_or_resume()
    assert progress.tutorial_completed_at == timestamp
    assert all(stage.status == "completed" for stage in service.snapshot(progress).stages)


@pytest.mark.parametrize("source", list(State))
@pytest.mark.parametrize("target", list(State))
def test_complete_state_transition_matrix(source, target):
    expected_edges = {
        ("not_started", "tutorial_in_progress"),
        ("tutorial_in_progress", "tutorial_completed"),
        ("tutorial_completed", "assessment_available"),
        ("assessment_available", "assessment_in_progress"),
        ("assessment_in_progress", "assessment_available"),
        ("assessment_in_progress", "graduated"),
    }
    if source == target or (source, target) in expected_edges:
        validate_transition(source, target)
    else:
        with pytest.raises(ProgressionConflict):
            validate_transition(source, target)


def test_unknown_transition_state():
    with pytest.raises(ProgressionConflict):
        validate_transition("unknown", "not_started")


def test_trusted_failed_assessment_preserves_progress(db, learner):
    service = ProgressionService(db, learner.id)
    progress = finish_tutorial(service)
    completion_time = progress.tutorial_completed_at
    # Controlled fixture simulates the future trusted assessment service.
    validate_transition(progress.state, State.ASSESSMENT_IN_PROGRESS)
    progress.state = State.ASSESSMENT_IN_PROGRESS
    progress.best_score = 65
    db.flush()
    assert not assessment_is_eligible(progress)
    assert service.snapshot(progress).assessmentLockReason == "assessment_in_progress"
    validate_transition(progress.state, State.ASSESSMENT_AVAILABLE)
    progress.state = State.ASSESSMENT_AVAILABLE
    db.flush()
    resumed = service.start_or_resume()
    assert resumed.completed_stages == ALL_STAGES
    assert resumed.tutorial_completed_at == completion_time
    assert resumed.best_score == 65
    assert assessment_is_eligible(resumed)


def test_graduation_is_permanent_and_allows_retries(db, learner):
    service = ProgressionService(db, learner.id)
    progress = finish_tutorial(service)
    # Graduation orchestration is deliberately outside this service.
    progress.state = State.GRADUATED
    progress.graduated = True
    progress.graduated_at = datetime.now(timezone.utc)
    progress.best_score = 90
    db.flush()
    graduated_at = progress.graduated_at
    resumed = service.start_or_resume()
    service.complete_verified_stage(6)
    assert assessment_is_eligible(resumed)
    assert resumed.state == State.GRADUATED
    assert resumed.graduated
    assert resumed.graduated_at == graduated_at
    assert resumed.best_score == 90
    with pytest.raises(ProgressionConflict):
        validate_transition(resumed.state, State.ASSESSMENT_AVAILABLE)


def new_persistent_learner(engine):
    with sessionmaker(engine).begin() as session:
        user = UserProfile()
        repositories.store(session, user)
        return user.id


def test_progress_survives_new_connections(storage_engine):
    engine, _ = storage_engine
    user_id = new_persistent_learner(engine)
    with sessionmaker(engine).begin() as session:
        service = ProgressionService(session, user_id)
        service.start_or_resume()
        service.complete_verified_stage(1)
    with sessionmaker(engine).begin() as session:
        snapshot = ProgressionService(session, user_id).snapshot(
            ProgressionService(session, user_id).start_or_resume())
        assert snapshot.currentStage == 2
        assert snapshot.completedStages == [1]


def test_concurrent_initialization_and_start(storage_engine):
    engine, _ = storage_engine
    user_id = new_persistent_learner(engine)
    barrier = Barrier(4)
    def start():
        barrier.wait(timeout=10)
        with sessionmaker(engine).begin() as session:
            progress = ProgressionService(session, user_id).start_or_resume()
            return progress.id, progress.current_stage, list(progress.completed_stages)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: start(), range(4)))
    assert len({result[0] for result in results}) == 1
    assert all(result[1:] == (1, []) for result in results)


def test_concurrent_duplicate_completions(storage_engine):
    engine, _ = storage_engine
    user_id = new_persistent_learner(engine)
    with sessionmaker(engine).begin() as session:
        ProgressionService(session, user_id).start_or_resume()
    barrier = Barrier(4)
    def complete():
        barrier.wait(timeout=10)
        with sessionmaker(engine).begin() as session:
            return list(ProgressionService(session, user_id).complete_verified_stage(1).completed_stages)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: complete(), range(4)))
    assert results == [[1]] * 4
    with sessionmaker(engine).begin() as session:
        progress = ProgressionService(session, user_id).get_or_initialize()
        assert progress.current_stage == 2
        assert not assessment_is_eligible(progress)


def test_completion_transaction_rollback(storage_engine):
    engine, _ = storage_engine
    user_id = new_persistent_learner(engine)
    with sessionmaker(engine).begin() as session:
        service = ProgressionService(session, user_id)
        service.start_or_resume()
        for stage in ALL_STAGES[:-1]:
            service.complete_verified_stage(stage)
    with pytest.raises(RuntimeError):
        with sessionmaker(engine).begin() as session:
            ProgressionService(session, user_id).complete_verified_stage(6)
            raise RuntimeError("simulated downstream failure")
    with sessionmaker(engine).begin() as session:
        progress = ProgressionService(session, user_id).get_or_initialize()
        assert progress.completed_stages == [1, 2, 3, 4, 5]
        assert progress.current_stage == 6
        assert progress.state == State.TUTORIAL_IN_PROGRESS
        assert progress.tutorial_completed_at is None
        assert not assessment_is_eligible(progress)


def test_initialization_rollback(storage_engine):
    engine, _ = storage_engine
    user_id = new_persistent_learner(engine)
    with pytest.raises(RuntimeError):
        with sessionmaker(engine).begin() as session:
            ProgressionService(session, user_id).start_or_resume()
            raise RuntimeError("simulated failure")
    with sessionmaker(engine)() as session:
        assert repositories.get_progress(session, user_id) is None


@pytest.fixture
def progression_client(auth_setup, storage_engine):
    settings, verifier, token, subject, _ = auth_setup
    engine, _ = storage_engine
    app = create_app(settings)
    app.state.token_verifier = verifier
    with TestClient(app) as client:
        app.state.session_factory = sessionmaker(engine)
        yield client, token, engine


def test_protected_api_initial_start_resume_and_contract(progression_client):
    client, token, engine = progression_client
    headers = {"Authorization": "Bearer " + token()}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    first = client.get("/api/v1/level1/progression", headers=headers)
    assert first.status_code == 200
    assert first.json()["state"] == "not_started"
    assert first.json()["bestScore"] is None
    assert {"state", "assessmentEligible", "currentStage", "completedStagesCount",
            "totalStages", "xpBalance", "bestScore", "graduated"} <= first.json().keys()
    assert len(first.json()["stages"]) == 6
    started = client.post("/api/v1/level1/tutorial/start", headers=headers, json={})
    resumed = client.post("/api/v1/level1/tutorial/start", headers=headers)
    assert started.status_code == resumed.status_code == 200
    assert started.json() == resumed.json()
    assert resumed.json()["state"] == "tutorial_in_progress"
    assert resumed.json()["completedStages"] == []
    assert not resumed.json()["assessmentEligible"]
    assert client.get("/health").status_code == 200
    assert client.get("/health/db").status_code == 200
    schema = client.get("/openapi.json").json()
    for path in ("/api/v1/level1/progression", "/api/v1/level1/tutorial/start"):
        operation = next(iter(schema["paths"][path].values()))
        assert operation["security"]
    assert not any("complete" in path for path in schema["paths"])


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/v1/level1/progression"), ("POST", "/api/v1/level1/tutorial/start"),
])
def test_progression_requires_authentication(auth_setup, method, path):
    with TestClient(create_app(auth_setup[0])) as client:
        assert client.request(method, path).status_code == 401


@pytest.mark.parametrize("payload", [
    {"user_id": str(uuid4())}, {"state": "graduated"}, {"completedStages": [1, 2, 3, 4, 5, 6]},
    {"assessmentEligible": True}, {"bestScore": 100}, {"graduated": True}, {"currentStage": 6},
])
def test_client_cannot_assign_progression(progression_client, payload):
    client, token, _ = progression_client
    headers = {"Authorization": "Bearer " + token()}
    response = client.post("/api/v1/level1/tutorial/start", headers=headers, json=payload)
    assert response.status_code == 422
    assert client.get("/api/v1/level1/progression", headers=headers).json()["state"] == "not_started"


def test_cross_user_api_scope(progression_client):
    client, token, engine = progression_client
    first_headers = {"Authorization": "Bearer " + token()}
    second_headers = {"Authorization": "Bearer " + token(sub=str(uuid4()))}
    first_id = client.get("/api/v1/auth/me", headers=first_headers).json()["id"]
    client.post("/api/v1/level1/tutorial/start", headers=first_headers)
    with sessionmaker(engine).begin() as session:
        ProgressionService(session, UUID(first_id)).complete_verified_stage(1)
    second = client.get("/api/v1/level1/progression?user_id=" + first_id, headers=second_headers)
    assert second.status_code == 200
    assert second.json()["state"] == "not_started"
    started = client.post("/api/v1/level1/tutorial/start?state=graduated&user_id=" + first_id,
                          headers=second_headers, json={})
    assert started.json()["state"] == "tutorial_in_progress"
    assert started.json()["completedStages"] == []
    first = client.get("/api/v1/level1/progression", headers=first_headers)
    assert first.json()["state"] == "tutorial_in_progress"
    assert first.json()["completedStages"] == [1]
    assert first.json()["currentStage"] == 2


def test_legacy_initial_cursor_normalized(db, learner):
    progress = LevelProgress(user_id=learner.id)
    repositories.store(db, progress)
    assert progress.current_stage is None
    assert ProgressionService(db, learner.id).get_or_initialize().current_stage == 1


def test_nonsequential_stored_progress_fails_closed(db, learner):
    progress = LevelProgress(user_id=learner.id, state="tutorial_in_progress",
                             current_stage=3, completed_stages=[2])
    repositories.store(db, progress)
    with pytest.raises(ProgressionConflict):
        ProgressionService(db, learner.id).start_or_resume()
    assert progress.completed_stages == [2]


def test_api_failure_rolls_back_start(progression_client, monkeypatch, caplog):
    client, token, engine = progression_client
    headers = {"Authorization": "Bearer " + token()}
    with monkeypatch.context() as patch:
        def fail_snapshot(self, progress):
            raise OperationalError("private SQL", None, RuntimeError("private details"))
        patch.setattr(ProgressionService, "snapshot", fail_snapshot)
        response = client.post("/api/v1/level1/tutorial/start", headers=headers)
        assert response.status_code == 503
        assert response.json() == {"detail": "Progression storage unavailable"}
        assert "private details" not in caplog.text
    state = client.get("/api/v1/level1/progression", headers=headers).json()
    assert state["state"] == "not_started"
    assert state["completedStages"] == []


def test_api_reflects_trusted_completion(progression_client):
    client, token, engine = progression_client
    headers = {"Authorization": "Bearer " + token()}
    user_id = UUID(client.get("/api/v1/auth/me", headers=headers).json()["id"])
    with sessionmaker(engine).begin() as session:
        finish_tutorial(ProgressionService(session, user_id))
    response = client.get("/api/v1/level1/progression", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["assessmentEligible"]
    assert data["assessmentLockReason"] is None
    assert data["state"] == "assessment_available"
    assert data["completedStages"] == ALL_STAGES
    assert data["currentStage"] is None
