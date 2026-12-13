from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.main import create_app
from test_auth import auth_setup

ORIGIN = "https://demo.example.test"
PROGRESSION = "/api/v1/level1/progression"
START = "/api/v1/level1/tutorial/start"


@pytest.fixture
def client():
    settings = Settings(_env_file=None, postgres_db="test", postgres_user="test",
                        postgres_password=token_urlsafe(), cors_allowed_origins=(ORIGIN,),
                        supabase_url="https://project.example.test")
    with TestClient(create_app(settings)) as client:
        yield client


def preflight(client, *, origin=ORIGIN, method="POST", headers="authorization,content-type"):
    return client.options(START, headers={
        "Origin": origin,
        "Access-Control-Request-Method": method,
        "Access-Control-Request-Headers": headers,
    })


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_allowed_preflight_for_bearer_and_json(client, method):
    response = preflight(client, method=method)
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert "Origin" in response.headers["Vary"]
    assert set(response.headers["Access-Control-Allow-Methods"].split(", ")) == {"GET", "POST"}
    allowed_headers = response.headers["Access-Control-Allow-Headers"].lower().split(", ")
    assert {"authorization", "content-type"} <= set(allowed_headers)
    assert "Access-Control-Allow-Credentials" not in response.headers


@pytest.mark.parametrize("origin", ["https://other.example.test", "https://demo.example.test:8443", "null"])
def test_denied_origin_receives_no_cross_origin_access(client, origin):
    rejected = preflight(client, origin=origin)
    assert rejected.status_code == 400
    assert "Access-Control-Allow-Origin" not in rejected.headers

    response = client.get("/health", headers={"Origin": origin})
    assert response.status_code == 200
    assert "Access-Control-Allow-Origin" not in response.headers


@pytest.mark.parametrize("method,headers", [
    ("DELETE", "authorization"),
    ("POST", "authorization,x-unapproved-header"),
])
def test_preflight_rejects_unsupported_method_or_header(client, method, headers):
    assert preflight(client, method=method, headers=headers).status_code == 400


@pytest.mark.parametrize("token", [None, "invalid.token.value"])
def test_allowed_origin_still_requires_valid_jwt(client, token):
    headers = {"Origin": ORIGIN}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    response = client.get(PROGRESSION, headers=headers)
    assert response.status_code == 401
    assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_bearer_authenticated_get_and_post_return_cors_headers(storage_engine, auth_setup):
    engine, _ = storage_engine
    settings, verifier, token, *_ = auth_setup
    app = create_app(settings.model_copy(update={"cors_allowed_origins": (ORIGIN,)}))
    app.state.token_verifier = verifier
    headers = {"Origin": ORIGIN, "Authorization": f"Bearer {token()}"}
    with TestClient(app) as client:
        app.state.session_factory = sessionmaker(bind=engine)
        before = client.get(PROGRESSION, headers=headers)
        started = client.post(START, headers=headers, json={})
        for response in (before, started):
            assert response.status_code == 200
            assert response.headers["Access-Control-Allow-Origin"] == ORIGIN
            assert "Access-Control-Allow-Credentials" not in response.headers
        assert before.json()["state"] == "not_started"
        assert started.json()["state"] == "tutorial_in_progress"


def test_same_origin_deployment_needs_no_cors_configuration():
    settings = Settings(_env_file=None, postgres_db="test", postgres_user="test",
                        postgres_password=token_urlsafe(), cors_allowed_origins=())
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert "Access-Control-Allow-Origin" not in response.headers
        assert preflight(client).status_code == 405
