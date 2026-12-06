from dataclasses import dataclass, field
from typing import Protocol


class ProviderError(Exception):
    """The provider cannot read this image. Retrying will not help."""


class ProviderNotConfigured(ProviderError):
    """The chosen provider has no API key. A deployment problem, not a problem with the page."""


class TransientProviderError(ProviderError):
    """A temporary problem (timeout, rate limit, outage). Retrying may help."""


@dataclass(frozen=True)
class Segment:
    text: str
    confidence: float
    # Other possible readings, when the provider offers them. Never the written word itself.
    alternatives: tuple[str, ...] = ()


@dataclass(frozen=True)
class TranscriptionResult:
    """Lyrfold's own shape. Whatever a provider answers is converted to this inside its
    adapter, so provider-specific responses never reach the domain (spec, section 12)."""

    text: str
    segments: list[Segment] = field(default_factory=list)


class TranscriptionProvider(Protocol):
    # The spec sketches `transcribe(image_url)`. Photos here live in private storage with no
    # public URL, so the provider receives the bytes instead.
    name: str

    async def transcribe(self, image: bytes, content_type: str) -> TranscriptionResult: ...
