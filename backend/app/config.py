from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from urllib.parse import urlsplit
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
NonEmptyStr = Annotated[str, Field(min_length=1)]
SSLMode = Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
    )

    postgres_host: NonEmptyStr = "127.0.0.1"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: NonEmptyStr
    postgres_user: NonEmptyStr
    postgres_password: SecretStr = Field(min_length=1)
    postgres_sslmode: SSLMode = "prefer"
    supabase_url: str = ""
    supabase_jwt_audience: Literal["authenticated"] = "authenticated"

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

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
            query={"sslmode": self.postgres_sslmode},
        )
