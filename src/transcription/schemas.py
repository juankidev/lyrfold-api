import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.transcription.constants import (
    MAX_CONTENT_LENGTH,
    JobStatus,
    VersionSource,
    VersionStatus,
)


class UncertainSpan(BaseModel):
    """A doubtful stretch of `content`, by character offsets, with other possible readings."""

    start: int = Field(ge=0)
    end: int = Field(ge=0)
    alternatives: list[str]


class TranscriptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    poem_id: uuid.UUID
    version_number: int
    status: VersionStatus
    source: VersionSource
    content: str
    uncertain_spans: list[UncertainSpan]
    created_at: datetime
    updated_at: datetime


class TranscriptionUpdate(BaseModel):
    """Only what changed. The only status a client may set here is `reviewed`; `final` is
    reached through the finalize endpoint."""

    content: str | None = Field(default=None, max_length=MAX_CONTENT_LENGTH)
    status: Literal["reviewed"] | None = None


class JobRead(BaseModel):
    id: uuid.UUID
    page_id: uuid.UUID
    status: JobStatus
    # A stable error code (never provider text), or null.
    error: str | None
