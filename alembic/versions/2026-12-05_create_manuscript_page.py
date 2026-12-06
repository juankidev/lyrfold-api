"""create manuscript_page

Revision ID: 0002_create_manuscript_page
Revises: 0001_create_poem
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_create_manuscript_page"
down_revision: str | None = "0001_create_poem"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "manuscript_page",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("poem_id", sa.Uuid(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(length=300), nullable=False),
        sa.Column("content_type", sa.String(length=50), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("rotation", sa.Integer(), nullable=False),
        sa.Column("crop_x", sa.Float(), nullable=True),
        sa.Column("crop_y", sa.Float(), nullable=True),
        sa.Column("crop_width", sa.Float(), nullable=True),
        sa.Column("crop_height", sa.Float(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "page_number >= 1", name=op.f("manuscript_page_page_number_positive_check")
        ),
        sa.CheckConstraint(
            "rotation IN (0, 90, 180, 270)", name=op.f("manuscript_page_rotation_valid_check")
        ),
        sa.CheckConstraint(
            "(crop_x IS NULL) = (crop_y IS NULL) AND (crop_x IS NULL) = (crop_width IS NULL) "
            "AND (crop_x IS NULL) = (crop_height IS NULL)",
            name=op.f("manuscript_page_crop_all_or_none_check"),
        ),
        sa.ForeignKeyConstraint(
            ["poem_id"], ["poem.id"], name=op.f("manuscript_page_poem_id_fkey"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("manuscript_page_pkey")),
        sa.UniqueConstraint(
            "poem_id",
            "page_number",
            name="manuscript_page_poem_id_page_number_key",
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    op.create_index(
        op.f("manuscript_page_poem_id_idx"), "manuscript_page", ["poem_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("manuscript_page_poem_id_idx"), table_name="manuscript_page")
    op.drop_table("manuscript_page")
