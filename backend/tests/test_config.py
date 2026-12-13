from secrets import token_urlsafe

import pytest
from pydantic import ValidationError

from app.config import MigrationSettings, Settings


def test_database_url_uses_configured_login_and_ssl_mode(monkeypatch):
    password = token_urlsafe() + "%@:/"
    monkeypatch.setenv("POSTGRES_HOST", "postgres.example.test")
    monkeypatch.setenv("POSTGRES_PORT", "6544")
    monkeypatch.setenv("POSTGRES_DB", "insyte_test")
    monkeypatch.setenv("POSTGRES_USER", "insyte_test")
    monkeypatch.setenv("POSTGRES_PASSWORD", password)
    monkeypatch.setenv("POSTGRES_SSLMODE", "require")

    url = Settings(_env_file=None).database_url

    assert url.drivername == "postgresql+psycopg"
    assert (url.host, url.port, url.database) == ("postgres.example.test", 6544, "insyte_test")
    assert url.username == "insyte_test"
    assert url.password == password
    assert url.query["sslmode"] == "require"
    assert password not in str(url)


def test_migrations_require_separate_credentials(monkeypatch):
    for field in ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        monkeypatch.delenv(f"MIGRATION_{field}", raising=False)
        monkeypatch.setenv(field, "runtime-only")
    assert Settings(_env_file=None).database_url.username == "runtime-only"
    with pytest.raises(ValidationError):
        MigrationSettings(_env_file=None)
    for field in ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        monkeypatch.setenv(f"MIGRATION_{field}", "migration-only")
    assert MigrationSettings(_env_file=None).database_url.username == "migration-only"
    assert Settings(_env_file=None).database_url.username == "runtime-only"


def test_verify_full_uses_explicit_trusted_ca(tmp_path):
    config = dict(_env_file=None, postgres_db="test", postgres_user="test",
                  postgres_password=token_urlsafe(), postgres_sslmode="verify-full")
    with pytest.raises(ValidationError, match="requires a CA file"):
        Settings(**config, postgres_sslrootcert=None)
    certificate = tmp_path / "test-ca.pem"
    certificate.touch()
    assert Settings(**config, postgres_sslrootcert=certificate).database_url.query == {
        "sslmode": "verify-full", "sslrootcert": str(certificate),
    }


def test_cors_allows_explicit_origins_from_environment(monkeypatch):
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", '["https://demo.example.test","http://[::1]:3000"]')
    settings = Settings(_env_file=None, postgres_db="test", postgres_user="test", postgres_password=token_urlsafe())
    assert settings.cors_allowed_origins == ("https://demo.example.test", "http://[::1]:3000")


@pytest.mark.parametrize("origin", [
    "*", "https://*.example.test", "null", "https://demo.example.test/", "https://demo.example.test/path",
    "https://demo.example.test?query=1", "https://demo.example.test#fragment",
    "https://account:password@demo.example.test", "http://demo.example.test", "https://demo.example.test:443",
])
def test_cors_rejects_invalid_browser_origins(origin):
    with pytest.raises(ValidationError, match="cors_allowed_origins"):
        Settings(_env_file=None, postgres_db="test", postgres_user="test",
                 postgres_password=token_urlsafe(), cors_allowed_origins=(origin,))
