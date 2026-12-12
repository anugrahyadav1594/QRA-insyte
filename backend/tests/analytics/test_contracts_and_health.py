"""Baseline contract and API liveness tests for the Insyte repo setup."""

from decimal import Decimal

from fastapi.testclient import TestClient

from app.domain.level1 import (
    RUBRIC_TOTAL_MARKS,
    RUBRIC_WEIGHTS,
    ReasonCode,
    SkillDimension,
)
from app.config import Settings
from app.main import create_app


def test_rubric_weights_sum_to_100() -> None:
    """The six Level 1 skill rubric dimensions must sum exactly to 100."""
    assert set(RUBRIC_WEIGHTS.keys()) == set(SkillDimension)
    assert sum(RUBRIC_WEIGHTS.values(), Decimal("0")) == RUBRIC_TOTAL_MARKS


def test_expected_reason_codes_present() -> None:
    """Ensure all required deterministic reason codes are defined."""
    assert {code.value for code in ReasonCode} == {
        "EXACT_MATCH",
        "WITHIN_TOLERANCE",
        "OUTSIDE_TOLERANCE",
        "INVALID_INPUT",
        "INSUFFICIENT_DATA",
    }


def test_health_live_endpoint() -> None:
    """Liveness probe returns 200 ok without exposing internal details."""
    client = TestClient(create_app(Settings(postgres_db="test", postgres_user="test", postgres_password="test-only", _env_file=None)))
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
