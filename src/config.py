from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App-wide settings. Domain-specific ones live in each domain's own `config.py`."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ENVIRONMENT: str = "local"
    DATABASE_URL: str = "postgresql+asyncpg://lyrfold:lyrfold@localhost:5433/lyrfold"
    # Broker and result store for background jobs (Celery).
    REDIS_URL: str = "redis://localhost:6380/0"
    # Explicit origins only: never "*" (see the security rules in the spec).
    CORS_ORIGINS: list[str] = Field(default_factory=list)


settings = Settings()
