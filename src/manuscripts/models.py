import uuid

from sqlalchemy import CheckConstraint, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base, TimestampMixin


class ManuscriptPage(TimestampMixin, Base):
    __tablename__ = "manuscript_page"
    __table_args__ = (
        # Deferred so a reorder can renumber several pages inside one transaction.
        UniqueConstraint(
            "poem_id",
            "page_number",
            name="manuscript_page_poem_id_page_number_key",
            deferrable=True,
            initially="DEFERRED",
        ),
        CheckConstraint("page_number >= 1", name="page_number_positive"),
        CheckConstraint("rotation IN (0, 90, 180, 270)", name="rotation_valid"),
        CheckConstraint(
            "(crop_x IS NULL) = (crop_y IS NULL) AND (crop_x IS NULL) = (crop_width IS NULL) "
            "AND (crop_x IS NULL) = (crop_height IS NULL)",
            name="crop_all_or_none",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    poem_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("poem.id", ondelete="CASCADE"), index=True
    )
    page_number: Mapped[int] = mapped_column(Integer)

    # The original photo. It is never modified: rotation and crop below are only metadata
    # for how to show it.
    storage_key: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(50))
    size_bytes: Mapped[int] = mapped_column(Integer)

    rotation: Mapped[int] = mapped_column(Integer, default=0)
    # Fractions (0 to 1) of the photo as taken, before turning. All four or none.
    crop_x: Mapped[float | None] = mapped_column(Float, default=None)
    crop_y: Mapped[float | None] = mapped_column(Float, default=None)
    crop_width: Mapped[float | None] = mapped_column(Float, default=None)
    crop_height: Mapped[float | None] = mapped_column(Float, default=None)
