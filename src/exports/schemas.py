import re
import uuid

from pydantic import BaseModel, field_validator

from src.exports.constants import DEFAULT_LANGUAGE, LABELS, ExportFormat, ExportStatus


class ExportCreate(BaseModel):
    format: ExportFormat
    include_original_pages: bool = False
    # The language of the document's own labels, e.g. "es" or "es-AR". Unknown languages fall
    # back to English; the poem itself is never translated.
    language: str = DEFAULT_LANGUAGE

    @field_validator("language")
    @classmethod
    def _base_language(cls, value: str) -> str:
        base = re.split(r"[-_]", value.strip().lower())[0]
        return base if base in LABELS else DEFAULT_LANGUAGE


class ExportRead(BaseModel):
    id: uuid.UUID
    poem_id: uuid.UUID
    format: ExportFormat
    status: ExportStatus
    download_url: str | None
    filename: str | None
    # A stable error code, or null.
    error: str | None
