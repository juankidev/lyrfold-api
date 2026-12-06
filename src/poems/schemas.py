import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.poems.constants import TITLE_MAX_LENGTH, PoemStatus


class PoemCreate(BaseModel):
    # Empty is allowed: the title can be set later.
    title: str = Field(default="", max_length=TITLE_MAX_LENGTH)

    @field_validator("title")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class PoemUpdate(BaseModel):
    """Only what changed. `null` is not a value: send the field only to change it."""

    title: str | None = Field(default=None, max_length=TITLE_MAX_LENGTH)
    status: PoemStatus | None = None

    @field_validator("title")
    @classmethod
    def _strip(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None


class PoemSummary(BaseModel):
    """What the library list shows for each poem."""

    id: uuid.UUID
    title: str
    status: PoemStatus
    page_count: int
    # First page's photo, or null while the poem has no page.
    cover_image_url: str | None
    updated_at: datetime


class PoemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    status: PoemStatus
    created_at: datetime
    updated_at: datetime
