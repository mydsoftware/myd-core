from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MYD_", env_file=".env", extra="ignore")
    env: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./data/myd-core.db"
    storage_root: Path = Path("./data/objects")
    bootstrap_token: SecretStr = SecretStr("")
    system_token: SecretStr = SecretStr("")
    token_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1, le=100 * 1024 * 1024)


@lru_cache
def get_settings() -> Settings:
    return Settings()
