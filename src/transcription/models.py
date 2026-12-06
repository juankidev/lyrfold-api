import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base, TimestampMixin


class TranscriptionVersion(TimestampMixin, Base):
    __tablename__ = "transcription_version"
    __table_args__ = (
        UniqueConstraint(
            "poem_id", "version_number", name="transcription_version_poem_id_number_key"
        ),
        CheckConstraint("version_number >= 1", name="version_number_positive"),
        CheckConstraint("status IN ('draft', 'reviewed', 'final')", name="status_valid"),
        CheckConstraint("source IN ('ai', 'manual', 'mixed')", name="source_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    poem_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("poem.id", ondelete="CASCADE"), index=True
    )
    version_number: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="draft")
    source: Mapped[str] = mapped_column(String(10))
    # [{"start": int, "end": int, "alternatives": [str]}], offsets into `content`.
    uncertain_spans: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


class TranscriptionJob(TimestampMixin, Base):
    __tablename__ = "transcription_job"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'failed')", name="status_valid"
        ),
        # One active job per page: a double click or a reload cannot duplicate the work.
        Index(
            "transcription_job_page_id_active_key",
            "page_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'processing')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    page_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("manuscript_page.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="queued")
    provider: Mapped[str] = mapped_column(String(50))
    # A stable code, never provider text or a stack trace.
    error_code: Mapped[str | None] = mapped_column(String(50), default=None)
    attempts: Mapped[int] = mapped_column(Integer, default=0)

    # What the provider read on this page, kept until every page is done and the poem's
    # version is assembled from them.
    result_text: Mapped[str | None] = mapped_column(Text, default=None)
    result_spans: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, default=None)
    assembled_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("transcription_version.id", ondelete="SET NULL"), default=None
    )

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
