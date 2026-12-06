from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class StorageConfig(BaseSettings):
    """Where manuscript images live. Credentials come from the environment, never from code."""

    model_config = SettingsConfigDict(env_prefix="STORAGE_", env_file=".env", extra="ignore")

    # "local" keeps files on disk (development); "s3" uses any S3-compatible service.
    BACKEND: Literal["local", "s3"] = "local"
    LOCAL_ROOT: Path = Path("var/storage")

    S3_BUCKET: str | None = None
    S3_ENDPOINT: str | None = None
    S3_REGION: str | None = None
    S3_ACCESS_KEY_ID: str | None = None
    S3_SECRET_ACCESS_KEY: str | None = None


storage_settings = StorageConfig()
