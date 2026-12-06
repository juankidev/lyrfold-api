from functools import lru_cache

from src.transcription.claude_provider import ClaudeTranscriptionProvider
from src.transcription.config import TranscriptionConfig, transcription_settings
from src.transcription.gemini_provider import GeminiTranscriptionProvider
from src.transcription.provider import (
    ProviderNotConfigured,
    Segment,
    TranscriptionProvider,
    TranscriptionResult,
)

DEMO_TEXT = (
    "Te busqué entre los silencios,\n"
    "donde el viento nombró tu ausencia.\n"
    "\n"
    "Hoy la lluvia escribe en los cristales\n"
    "lo que nunca supe decirte."
)


class DemoTranscriptionProvider:
    """Stand-in that does not read the image: it always answers with the same short poem and
    two doubtful words. It lets the whole flow run (queue, worker, versions, review) before a
    real provider is chosen. Never use it to judge transcription quality."""

    name = "demo"

    async def transcribe(self, image: bytes, content_type: str) -> TranscriptionResult:
        return TranscriptionResult(
            text=DEMO_TEXT,
            segments=[
                Segment("Te busqué entre los silencios,", 0.97),
                Segment("nombró", 0.61, ("nombre", "hombre", "sombra")),
                Segment("tu ausencia.", 0.93),
                Segment("cristales", 0.7, ("cristales", "cristal")),
                Segment("lo que nunca supe decirte.", 0.95),
            ],
        )


def build_provider(config: TranscriptionConfig) -> TranscriptionProvider:
    if config.PROVIDER == "demo":
        return DemoTranscriptionProvider()
    if config.PROVIDER == "claude":
        if config.CLAUDE_API_KEY is None:
            raise ProviderNotConfigured("TRANSCRIPTION_CLAUDE_API_KEY is not set.")
        return ClaudeTranscriptionProvider(
            config.CLAUDE_API_KEY.get_secret_value(), config.CLAUDE_MODEL, config.TIMEOUT_SECONDS
        )
    if config.PROVIDER == "gemini":
        if config.GEMINI_API_KEY is None:
            raise ProviderNotConfigured("TRANSCRIPTION_GEMINI_API_KEY is not set.")
        return GeminiTranscriptionProvider(
            config.GEMINI_API_KEY.get_secret_value(),
            config.GEMINI_MODEL,
            config.TIMEOUT_SECONDS,
            config.GEMINI_THINKING_LEVEL,
        )
    raise ProviderNotConfigured(f"Unknown transcription provider {config.PROVIDER!r}")


@lru_cache
def get_provider() -> TranscriptionProvider:
    """The configured provider, built once per process."""
    return build_provider(transcription_settings)
