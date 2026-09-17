"""add news groups

Revision ID: a1f5c8d3e720
Revises: b7c4e9a2f1d8
Create Date: 2026-09-16 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a1f5c8d3e720"
down_revision: str | Sequence[str] | None = "b7c4e9a2f1d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "news_entries",
        sa.Column("embedding", postgresql.ARRAY(sa.Float()), nullable=True),
    )
    op.create_table(
        "news_groups",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("tag_id", sa.String(length=36), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "news_group_entries",
        sa.Column("news_group_id", sa.String(length=36), nullable=False),
        sa.Column("news_entry_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(["news_group_id"], ["news_groups.id"]),
        sa.ForeignKeyConstraint(["news_entry_id"], ["news_entries.id"]),
        sa.PrimaryKeyConstraint("news_group_id", "news_entry_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("news_group_entries")
    op.drop_table("news_groups")
    op.drop_column("news_entries", "embedding")
