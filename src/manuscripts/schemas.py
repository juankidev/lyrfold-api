import uuid
from datetime import datetime
from typing import Self

from pydantic import BaseModel, Field, field_validator, model_validator

from src.manuscripts.constants import MIN_CROP_SIDE, ROTATIONS

# Allows for float rounding in what the browser sends (0.1 + 0.9 is not exactly 1.0).
_EPSILON = 1e-6


class Crop(BaseModel):
    """The part of the photo to show, as fractions of the photo as it was taken."""

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    width: float = Field(ge=MIN_CROP_SIDE, le=1)
    height: float = Field(ge=MIN_CROP_SIDE, le=1)

    @model_validator(mode="after")
    def _inside_the_photo(self) -> Self:
        if self.x + self.width > 1 + _EPSILON or self.y + self.height > 1 + _EPSILON:
            raise ValueError("the crop must stay inside the photo")
        return self


class PageUpdate(BaseModel):
    """Only what changed. For `rotation` and `page_number`, `null` means "not changed";
    for `crop`, an explicit `null` removes the crop."""

    rotation: int | None = None
    page_number: int | None = Field(default=None, ge=1)
    crop: Crop | None = None

    @field_validator("rotation")
    @classmethod
    def _quarter_turns_only(cls, value: int | None) -> int | None:
        if value is not None and value not in ROTATIONS:
            raise ValueError("rotation must be 0, 90, 180 or 270")
        return value


class PageRead(BaseModel):
    id: uuid.UUID
    poem_id: uuid.UUID
    page_number: int
    original_image_url: str
    created_at: datetime
    rotation: int
    crop: Crop | None
