from enum import StrEnum

TITLE_MAX_LENGTH = 200


class PoemStatus(StrEnum):
    """Mirrors the statuses in the project spec (section 10)."""

    DRAFT = "draft"
    IN_REVIEW = "in_review"
    COMPLETED = "completed"
    ARCHIVED = "archived"


class ErrorCode:
    POEM_NOT_FOUND = "POEM_NOT_FOUND"
    POEM_NOT_ARCHIVED = "POEM_NOT_ARCHIVED"
