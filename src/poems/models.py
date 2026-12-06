import uuid

from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base, TimestampMixin
from src.poems.constants import TITLE_MAX_LENGTH, PoemStatus


class Poem(TimestampMixin, Base):
    __tablename__ = "poem"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'in_review', 'completed', 'archived')", name="status_valid"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # May be empty: a poem can be created before it has a title (the UI shows "Untitled").
    title: Mapped[str] = mapped_column(String(TITLE_MAX_LENGTH), default="")
    status: Mapped[str] = mapped_column(String(20), default=PoemStatus.DRAFT.value)
