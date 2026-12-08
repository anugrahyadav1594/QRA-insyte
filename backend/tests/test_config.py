from secrets import token_urlsafe

from app.config import Settings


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
