from secrets import token_urlsafe
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import get_session
from app.main import create_app


@pytest.fixture
def client():
    settings = Settings(
        _env_file=None,
        postgres_db="health_test",
        postgres_user="health_test",
        postgres_password=token_urlsafe(),
    )
    with TestClient(create_app(settings)) as client:
        yield client


def test_api_health_does_not_open_a_database_session(client):
    session_dependency = Mock(side_effect=AssertionError("Unexpected database access"))
    client.app.dependency_overrides[get_session] = session_dependency

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    session_dependency.assert_not_called()


def test_database_health_executes_a_query(client):
    session = Mock(spec=Session)
    client.app.dependency_overrides[get_session] = lambda: session

    response = client.get("/health/db")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    session.execute.assert_called_once()
    assert str(session.execute.call_args.args[0]) == "SELECT 1"


def test_database_health_returns_safe_error_and_logs_failure(client, caplog):
    driver_message = "private connection information"
    session = Mock(spec=Session)
    session.execute.side_effect = OperationalError(
        "SELECT 1", None, RuntimeError(driver_message)
    )
    client.app.dependency_overrides[get_session] = lambda: session

    response = client.get("/health/db")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    assert "PostgreSQL health check failed (OperationalError)" in caplog.text
    assert driver_message not in caplog.text


def test_swagger_and_openapi_expose_health_checks(client):
    docs = client.get("/docs")
    schema = client.get("/openapi.json")

    assert docs.status_code == 200
    assert "Swagger UI" in docs.text
    assert schema.status_code == 200
    paths = schema.json()["paths"]
    assert "200" in paths["/health"]["get"]["responses"]
    assert "503" in paths["/health/db"]["get"]["responses"]
