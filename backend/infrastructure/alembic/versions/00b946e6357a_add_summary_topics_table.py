"""add summary_topics table

Revision ID: 00b946e6357a
Revises: 48e92000b1c2
Create Date: 2026-09-20 00:00:02.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "00b946e6357a"
down_revision: str | Sequence[str] | None = "48e92000b1c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "summary_topics",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("summary_id", sa.String(length=36), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("tag_id", sa.String(length=36), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["summary_id"], ["summaries.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "summary_topic_entries",
        sa.Column("summary_topic_id", sa.String(length=36), nullable=False),
        sa.Column("news_entry_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["summary_topic_id"], ["summary_topics.id"], ondelete="cascade"
        ),
        sa.ForeignKeyConstraint(
            ["news_entry_id"], ["news_entries.id"], ondelete="cascade"
        ),
        sa.PrimaryKeyConstraint("summary_topic_id", "news_entry_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("summary_topic_entries")
    op.drop_table("summary_topics")
