from enum import StrEnum


class ExportFormat(StrEnum):
    DOCX = "docx"
    PDF = "pdf"


class ExportStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


MEDIA_TYPES = {
    ExportFormat.DOCX: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ExportFormat.PDF: "application/pdf",
}

# The document's own words (headings, "Untitled"). The poem is never translated.
LABELS = {
    "en": {"untitled": "Untitled", "manuscript": "Original manuscript", "page": "Page {number}"},
    "es": {
        "untitled": "Sin título",
        "manuscript": "Manuscrito original",
        "page": "Página {number}",
    },
}
DEFAULT_LANGUAGE = "en"


class ErrorCode:
    EXPORT_NOT_FOUND = "EXPORT_NOT_FOUND"
    EXPORT_NOT_READY = "EXPORT_NOT_READY"
    NOTHING_TO_EXPORT = "NOTHING_TO_EXPORT"
    QUEUE_UNAVAILABLE = "QUEUE_UNAVAILABLE"
    EXPORT_FAILED = "EXPORT_FAILED"
