import uuid

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base, TimestampMixin


class Export(TimestampMixin, Base):
    __tablename__ = "export"
    __table_args__ = (
        CheckConstraint("format IN ('docx', 'pdf')", name="format_valid"),
        CheckConstraint("status IN ('pending', 'ready', 'failed')", name="status_valid"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    poem_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("poem.id", ondelete="CASCADE"), index=True
    )
    format: Mapped[str] = mapped_column(String(10))
    include_original_pages: Mapped[bool] = mapped_column(Boolean, default=False)
    language: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    # Set when ready. The export is a derived file: the poem's text is never changed by it.
    storage_key: Mapped[str | None] = mapped_column(String(300), default=None)
    filename: Mapped[str | None] = mapped_column(String(200), default=None)
    error_code: Mapped[str | None] = mapped_column(String(50), default=None)
