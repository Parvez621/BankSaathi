
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "BankSaathi"
    app_env: Literal["development", "production"] = "development"

    allowed_hosts: list[str] = ["localhost", "127.0.0.1", "testserver"]
    cors_origins: list[str] = []

    speech_api_key: SecretStr | None = None
    azure_speech_key: SecretStr | None = None
    azure_speech_resource: str | None = Field(
        default=None, pattern=r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
    )
    database_path: Path = Path("banksaathi.sqlite3")
    session_ttl_seconds: int = Field(default=86400, ge=60, le=604800)
    demo_account_prefix: str = Field(default="9999", pattern=r"^[0-9]{4,12}$")
    demo_account_min_length: int = Field(default=10, ge=8, le=24)
    demo_account_max_length: int = Field(default=12, ge=8, le=24)
    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}$")

    @model_validator(mode="after")
    def validate_demo_account_format(self):
        if not len(self.demo_account_prefix) < self.demo_account_min_length <= self.demo_account_max_length:
            raise ValueError("Invalid demo account length range or prefix")
        return self

    @field_validator("cors_origins")
    @classmethod
    def require_explicit_origins(cls, origins: list[str]):
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or "*" in parsed.netloc
                or parsed.username is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("CORS origins must be explicit HTTP origins")
        return origins

    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
