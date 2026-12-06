from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class TranscriptionConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TRANSCRIPTION_", env_file=".env", extra="ignore")

    # Gemini read the author's handwriting far better than Claude Haiku 5.5 in the 2026-12-05
    # comparison (see the spec). `demo` does not read the image and needs no key: set
    # TRANSCRIPTION_PROVIDER=demo to work without one.
    PROVIDER: Literal["demo", "claude", "gemini"] = "gemini"
    # Seconds to wait for the provider's answer to one page.
    # Gemini can take over a minute on a page while it "thinks" (measured: 33 s to 100 s).
    TIMEOUT_SECONDS: float = 180

    # Keys are secrets: never log them or put them in source control.
    CLAUDE_API_KEY: SecretStr | None = None
    CLAUDE_MODEL: str = "claude-haiku-5-5"
    GEMINI_API_KEY: SecretStr | None = None
    # ASSUMPTION: the id of a current Gemini Flash model. Check it against `models.list` and
    # change it without touching code.
    GEMINI_MODEL: str = "gemini-3.5-flash"
    # How much Gemini reasons before answering. Measured on two real manuscripts (2026-12-05):
    # `low` took 3 s but misread lines and lost capital letters; `medium` took 16 s and read
    # nearly as well as the default (33 to 195 s). Set it empty to leave the model's default.
    GEMINI_THINKING_LEVEL: Literal["minimal", "low", "medium", "high"] | None = "medium"


transcription_settings = TranscriptionConfig()
