"""add top story candidates table

Revision ID: b4d8f2a6c1e3
Revises: f3a8c5d1e9b2
Create Date: 2026-11-26 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b4d8f2a6c1e3"
down_revision: str | Sequence[str] | None = "f3a8c5d1e9b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "top_story_candidates",
        sa.Column("period", sa.String(length=8), nullable=False),
        sa.Column("item_id", sa.String(length=36), nullable=False),
        sa.Column("candidate_id", sa.String(length=36), nullable=False),
        sa.Column("tag_id", sa.String(length=36), nullable=False),
        sa.Column("publisher_count", sa.Integer(), nullable=False),
        sa.Column("importance", sa.Float(), nullable=False),
        sa.Column("also_only", sa.Boolean(), nullable=False),
        sa.Column("earliest_entry_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("latest_entry_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("period", "item_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("top_story_candidates")
