from enum import StrEnum

MAX_CONTENT_LENGTH = 200_000
MAX_ALTERNATIVES = 5
# Text read with less confidence than this is reported as uncertain, never silently kept.
UNCERTAIN_BELOW = 0.75
# Pages are joined with a blank line. ASSUMPTION: a page break is shown as a stanza break;
# the author fixes it in review if the stanza continues on the next page.
PAGE_SEPARATOR = "\n\n"

MAX_RETRIES = 3
# A busy provider (503, 429) takes a while to recover: 30 s, 60 s, 120 s.
RETRY_BASE_SECONDS = 30


class JobStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class VersionStatus(StrEnum):
    DRAFT = "draft"
    REVIEWED = "reviewed"
    FINAL = "final"


class VersionSource(StrEnum):
    AI = "ai"
    MANUAL = "manual"
    MIXED = "mixed"


class ErrorCode:
    JOB_NOT_FOUND = "JOB_NOT_FOUND"
    TRANSCRIPTION_NOT_FOUND = "TRANSCRIPTION_NOT_FOUND"
    QUEUE_UNAVAILABLE = "QUEUE_UNAVAILABLE"
    # Stored on a failed job, so the UI can say what happened without any provider detail.
    TRANSCRIPTION_FAILED = "TRANSCRIPTION_FAILED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    PROVIDER_NOT_CONFIGURED = "PROVIDER_NOT_CONFIGURED"
    NO_TEXT_FOUND = "NO_TEXT_FOUND"
    IMAGE_UNAVAILABLE = "IMAGE_UNAVAILABLE"
