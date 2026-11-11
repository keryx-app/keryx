"""add story candidates table

Revision ID: d7a2e4c8b1f3
Revises: c5e9a3b7d2f1
Create Date: 2026-11-11 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d7a2e4c8b1f3"
down_revision: str | Sequence[str] | None = "c5e9a3b7d2f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "story_candidates",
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
        sa.PrimaryKeyConstraint("item_id"),
    )
    op.create_index(
        op.f("ix_story_candidates_candidate_id"),
        "story_candidates",
        ["candidate_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_news_entries_date"), "news_entries", ["date"], unique=False
    )
    op.create_index(
        op.f("ix_news_group_entries_news_entry_id"),
        "news_group_entries",
        ["news_entry_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_news_group_entries_news_entry_id"), table_name="news_group_entries"
    )
    op.drop_index(op.f("ix_news_entries_date"), table_name="news_entries")
    op.drop_index(
        op.f("ix_story_candidates_candidate_id"), table_name="story_candidates"
    )
    op.drop_table("story_candidates")
