from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from secrets import token_urlsafe
from threading import Barrier
from unittest.mock import Mock
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi import HTTPException
from fastapi.testclient import TestClient
import jwt
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker
from jwt.exceptions import PyJWKClientConnectionError

from app.auth import AuthUnavailable, CurrentUser, InvalidToken, SupabaseTokenVerifier
from app.authorization import OwnedRecords, require_permission
from app.config import Settings
from app.main import create_app
from app.models import UserProfile
from app import repositories as repo
from test_storage import complete_for_constraints, evaluated_for_constraints, user_progress
from app.models import ReplaySession, Submission, XPTransaction, CodexUnlock


@pytest.fixture
def auth_setup(monkeypatch):
    settings = Settings(
        _env_file=None, postgres_user="test", postgres_password=token_urlsafe(),
        postgres_db="test", supabase_url="https://project.example.test",
    )
    verifier = SupabaseTokenVerifier(settings)
    private_key = ec.generate_private_key(ec.SECP256R1())
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(private_key.public_key()))
    jwk.update(kid="test-key", alg="ES256", use="sig")
    fetch = Mock(return_value={"keys": [jwk]})
    monkeypatch.setattr(verifier.keys, "fetch_data", fetch)
    subject = uuid4()

    def token(**overrides):
        now = int(datetime.now(timezone.utc).timestamp())
        claims = dict(iss=verifier.issuer, aud="authenticated", sub=str(subject),
                      exp=now + 300, iat=now, role="authenticated", is_anonymous=False)
        claims.update(overrides)
        return jwt.encode(claims, private_key, algorithm="ES256", headers={"kid": "test-key"})

    return settings, verifier, token, subject, fetch


def test_valid_signature_and_identity(auth_setup):
    _, verifier, token, subject, _ = auth_setup
    identity = verifier.verify(token())
    assert identity.subject == subject
    assert identity.issuer == verifier.issuer


@pytest.mark.parametrize("claims", [
    {"exp": 1}, {"iss": "https://wrong.example/auth/v1"}, {"aud": "other"},
    {"role": "anon"}, {"role": "service_role"}, {"is_anonymous": True},
    {"is_anonymous": "false"}, {"sub": "invalid-uuid"}, {"exp": None},
    {"iat": 9999999999}, {"nbf": 9999999999},
    {"exp": float("inf")},
])
def test_invalid_claims_rejected(auth_setup, claims):
    _, verifier, token, _, _ = auth_setup
    with pytest.raises(InvalidToken):
        verifier.verify(token(**claims))


@pytest.mark.parametrize("token_value", ["garbage", "a.b.c", "", "x" * 16385])
def test_malformed_token_rejected(auth_setup, token_value):
    with pytest.raises(InvalidToken):
        auth_setup[1].verify(token_value)


def test_wrong_signature_rejected(auth_setup):
    _, verifier, token, _, _ = auth_setup
    original = token()
    claims = jwt.decode(original, options={"verify_signature": False})
    forged = jwt.encode(claims, ec.generate_private_key(ec.SECP256R1()),
                        algorithm="ES256", headers={"kid": "test-key"})
    with pytest.raises(InvalidToken):
        verifier.verify(forged)


@pytest.mark.parametrize("algorithm", ["none", "HS256"])
def test_unapproved_algorithms_rejected(auth_setup, algorithm):
    _, verifier, token, _, _ = auth_setup
    claims = jwt.decode(token(), options={"verify_signature": False})
    forged = jwt.encode(claims, "" if algorithm == "none" else token_urlsafe(64),
                        algorithm=algorithm, headers={"kid": "test-key"})
    with pytest.raises(InvalidToken):
        verifier.verify(forged)


def test_missing_required_claim_rejected(auth_setup):
    _, verifier, token, _, _ = auth_setup
    # A missing claim can be tested through a correctly signed token with null.
    with pytest.raises(InvalidToken):
        verifier.verify(token(is_anonymous=None))


def test_rotation_refreshes_keys(auth_setup):
    _, verifier, token, _, fetch = auth_setup
    assert verifier.verify(token())
    new_key = ec.generate_private_key(ec.SECP256R1())
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(new_key.public_key()))
    jwk.update(kid="rotated-key", alg="ES256", use="sig")
    fetch.return_value = {"keys": [jwk]}
    verifier.keys._last_successful_fetch = 0
    claims = jwt.decode(token(), options={"verify_signature": False})
    rotated = jwt.encode(claims, new_key, algorithm="ES256", headers={"kid": "rotated-key"})
    assert verifier.verify(rotated)
    assert fetch.call_count == 2


@pytest.mark.parametrize("payload", [{"keys": []}, {"keys": "bad"}, [], {"unexpected": True}])
def test_unusable_provider_response(auth_setup, payload):
    _, verifier, token, _, fetch = auth_setup
    fetch.return_value = payload
    with pytest.raises(AuthUnavailable):
        verifier.verify(token())


def test_provider_network_failure(auth_setup):
    _, verifier, token, _, fetch = auth_setup
    fetch.side_effect = PyJWKClientConnectionError("private provider details")
    with pytest.raises(AuthUnavailable):
        verifier.verify(token())


def test_unknown_key_rejected(auth_setup):
    _, verifier, token, _, fetch = auth_setup
    fetch.return_value["keys"][0]["kid"] = "different-key"
    with pytest.raises(InvalidToken):
        verifier.verify(token())


def test_rsa_signature_supported(auth_setup):
    _, verifier, token, subject, fetch = auth_setup
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    jwk.update(kid="rsa-key", alg="RS256", use="sig")
    fetch.return_value = {"keys": [jwk]}
    claims = jwt.decode(token(), options={"verify_signature": False})
    encoded = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "rsa-key"})
    assert verifier.verify(encoded).subject == subject


def test_expired_key_cache_requires_provider_refresh(auth_setup):
    _, verifier, token, _, fetch = auth_setup
    encoded = token()
    verifier.verify(encoded)
    verifier.keys.jwk_set_cache.lifespan = 0
    fetch.side_effect = PyJWKClientConnectionError("outage")
    with pytest.raises(AuthUnavailable):
        verifier.verify(encoded)


def test_unconfigured_provider_fails_closed(auth_setup):
    settings = auth_setup[0].model_copy(update={"supabase_url": ""})
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/api/v1/auth/me").status_code == 401
        response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + auth_setup[2]()})
        assert response.status_code == 503


@pytest.mark.parametrize("header", [None, "Basic abc", "Bearer garbage", "Bearer"])
def test_endpoint_rejects_without_creating_profile(auth_setup, header):
    settings, verifier, _, _, _ = auth_setup
    app = create_app(settings)
    app.state.token_verifier = verifier
    with TestClient(app) as client:
        factory = Mock(side_effect=AssertionError("Database must not be accessed"))
        app.state.session_factory = factory
        response = client.get("/api/v1/auth/me", headers={"Authorization": header} if header else {})
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        factory.assert_not_called()


def test_provider_failure_is_safe_503(auth_setup, caplog):
    settings, verifier, token, _, fetch = auth_setup
    fetch.side_effect = PyJWKClientConnectionError("private provider details")
    app = create_app(settings)
    app.state.token_verifier = verifier
    with TestClient(app) as client:
        response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + token()})
        assert response.status_code == 503
        assert response.json() == {"detail": "Authentication service unavailable"}
        assert "private provider details" not in caplog.text


def test_swagger_bearer_and_public_health(auth_setup):
    app = create_app(auth_setup[0])
    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()
        assert schema["components"]["securitySchemes"]["SupabaseAccessToken"]["scheme"] == "bearer"
        assert schema["paths"]["/api/v1/auth/me"]["get"]["security"]
        assert "security" not in schema["paths"]["/health"]["get"]
        assert client.get("/health").status_code == 200


def test_protected_endpoint_and_mapping(auth_setup, storage_engine):
    settings, verifier, token, subject, _ = auth_setup
    engine, _ = storage_engine
    app = create_app(settings)
    app.state.token_verifier = verifier
    with TestClient(app) as client:
        app.state.session_factory = sessionmaker(engine)
        headers = {"Authorization": "Bearer " + token(), "X-User-ID": str(uuid4())}
        first = client.get("/api/v1/auth/me", headers=headers)
        second = client.get("/api/v1/auth/me?user_id=" + str(uuid4()), headers=headers)
        third = client.request("GET", "/api/v1/auth/me", headers=headers, json={"user_id": str(uuid4())})
        assert first.status_code == second.status_code == 200
        assert first.json() == second.json() == third.json()
        assert set(first.json()) == {"id"}
        assert first.json()["id"] != str(subject)
    with sessionmaker(engine)() as session:
        rows = session.scalars(select(UserProfile).where(UserProfile.auth_subject == subject)).all()
        assert len(rows) == 1
        assert str(rows[0].id) == first.json()["id"]


def test_concurrent_profile_creation(auth_setup, storage_engine):
    _, verifier, _, subject, _ = auth_setup
    engine, _ = storage_engine
    barrier = Barrier(4)
    def create():
        barrier.wait(timeout=10)
        with sessionmaker(engine).begin() as session:
            return repo.ensure_identity_profile(session, verifier.issuer, subject)
    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(lambda _: create(), range(4)))
    assert len(set(ids)) == 1
    with sessionmaker(engine)() as session:
        assert session.scalar(select(func.count()).select_from(UserProfile).where(
            UserProfile.auth_issuer == verifier.issuer, UserProfile.auth_subject == subject)) == 1


def test_identity_mapping_preserves_existing_profiles(db):
    existing = UserProfile()
    repo.store(db, existing)
    subject = existing.id
    mapped = repo.ensure_identity_profile(db, "https://test.example/auth/v1", subject)
    assert mapped != existing.id
    assert repo.get_user(db, existing.id).auth_subject is None
    assert repo.ensure_identity_profile(db, "https://other.example/auth/v1", subject) != mapped


def test_cross_user_authorization(db):
    owner, _ = user_progress(db)
    intruder, _ = user_progress(db)
    parent = evaluated_for_constraints(db, owner)
    replay = ReplaySession(user_id=owner.id, content_version="test", current_stage=1)
    repo.store(db, replay)
    repo.store(db, Submission(user_id=owner.id, replay_session_id=replay.id, stage=1,
                            checkpoint=0, answer_payload={}, idempotency_key="owned"))
    xp = XPTransaction(user_id=owner.id, attempt_id=parent.id, assessment_score=80,
                       previous_best_score=0, new_best_score=80, xp_earned=80, xp_balance=80, idempotency_key="award")
    repo.store(db, xp)
    repo.store(db, CodexUnlock(user_id=owner.id, source_attempt_id=parent.id))
    complete_for_constraints(db, parent, xp, unlocked=True)
    access = OwnedRecords(db, CurrentUser(intruder.id))
    assert access.profile().id == intruder.id
    assert access.progress().user_id == intruder.id
    assert access.unlocks() == []
    for operation in (lambda: access.replay(replay.id), lambda: access.attempt(parent.id),
                      lambda: access.cases(parent.id), lambda: access.submission("owned"),
                      lambda: access.xp_award(parent.id)):
        with pytest.raises(HTTPException) as error:
            operation()
        assert error.value.status_code == 404
    with pytest.raises(HTTPException) as error:
        require_permission(False)
    assert error.value.status_code == 403
