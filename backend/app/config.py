from pathlib import Path
from typing import Annotated, Literal

from pydantic import AnyHttpUrl, Field, FilePath, SecretStr, field_validator, model_validator
from urllib.parse import urlsplit
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
MIGRATION_ENV_FILE = ENV_FILE.with_name(".env.migrations")
NonEmptyStr = Annotated[str, Field(min_length=1)]
SSLMode = Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"]


class DatabaseSettings(BaseSettings):
    postgres_host: NonEmptyStr = "127.0.0.1"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: NonEmptyStr
    postgres_user: NonEmptyStr
    postgres_password: SecretStr = Field(min_length=1)
    postgres_sslmode: SSLMode = "prefer"
    postgres_sslrootcert: FilePath | None = None

    @model_validator(mode="after")
    def require_trusted_ca(self):
        if self.postgres_sslmode in ("verify-ca", "verify-full") and self.postgres_sslrootcert is None:
            raise ValueError("PostgreSQL certificate verification requires a CA file")
        return self

    @property
    def database_url(self) -> URL:
        query = {"sslmode": self.postgres_sslmode}
        if self.postgres_sslrootcert is not None:
            query["sslrootcert"] = str(self.postgres_sslrootcert)
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
            query=query,
        )


class Settings(DatabaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
    )

    supabase_url: str = ""
    supabase_jwt_audience: Literal["authenticated"] = "authenticated"
    cors_allowed_origins: tuple[str, ...] = ()

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        for origin in origins:
            url = AnyHttpUrl(origin)
            if (
                "*" in origin or url.username is not None or url.password is not None
                or url.path != "/" or url.query is not None or url.fragment is not None
                or origin != str(url).removesuffix("/")
                or (url.scheme == "http" and url.host not in {"localhost", "127.0.0.1", "[::1]"})
            ):
                raise ValueError("Use an exact HTTPS browser origin or an HTTP loopback origin")
        return origins

    @field_validator("supabase_url")
    @classmethod
    def validate_supabase_url(cls, value: str) -> str:
        if not value:
            return value
        url = urlsplit(value)
        if (
            url.scheme != "https" or not url.hostname or url.username or url.password
            or url.query or url.fragment or url.path not in ("", "/")
        ):
            raise ValueError("SUPABASE_URL must be an HTTPS origin")
        return value.rstrip("/")


class MigrationSettings(DatabaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MIGRATION_",
        env_file=MIGRATION_ENV_FILE,
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
    )
