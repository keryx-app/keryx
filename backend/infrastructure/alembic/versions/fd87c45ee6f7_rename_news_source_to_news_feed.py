"""rename_news_source_to_news_feed

Revision ID: fd87c45ee6f7
Revises: 00b946e6357a
Create Date: 2026-10-04 00:22:33.963962

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "fd87c45ee6f7"
down_revision: str | Sequence[str] | None = "00b946e6357a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.rename_table("news_sources", "news_feeds")
    op.alter_column(
        "news_entries",
        "news_source_id",
        new_column_name="news_feed_id",
        existing_type=sa.String(length=36),
        existing_nullable=False,
    )
    op.drop_constraint(
        "fk_news_entries_news_source_id_news_sources",
        "news_entries",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_news_entries_news_feed_id_news_feeds",
        "news_entries",
        "news_feeds",
        ["news_feed_id"],
        ["id"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "fk_news_entries_news_feed_id_news_feeds",
        "news_entries",
        type_="foreignkey",
    )
    op.rename_table("news_feeds", "news_sources")
    op.alter_column(
        "news_entries",
        "news_feed_id",
        new_column_name="news_source_id",
        existing_type=sa.String(length=36),
        existing_nullable=False,
    )
    op.create_foreign_key(
        "fk_news_entries_news_source_id_news_sources",
        "news_entries",
        "news_sources",
        ["news_source_id"],
        ["id"],
    )
