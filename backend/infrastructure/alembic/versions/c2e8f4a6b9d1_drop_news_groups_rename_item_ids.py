"""drop news groups and rename item ids to story update ids

Every reader now goes through `story_updates` (KER-220), so `news_groups`
and `news_group_entries` are dropped, and the item-key columns that hold
story update ids are renamed from `item_id` to `story_update_id`. Postgres
carries the rename into `reader_events`' check constraint and its unique
expression index.

Revision ID: c2e8f4a6b9d1
Revises: a7c3e9d1b5f2
Create Date: 2026-11-28 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c2e8f4a6b9d1"
down_revision: str | Sequence[str] | None = "a7c3e9d1b5f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RENAMED_TABLES = (
    "user_feed_items",
    "story_candidates",
    "top_story_candidates",
    "reader_events",
)


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_table("news_group_entries")
    op.drop_table("news_groups")
    for table in _RENAMED_TABLES:
        op.alter_column(table, "item_id", new_column_name="story_update_id")


def downgrade() -> None:
    """Downgrade schema. Rebuilds a group for every update with more than
    one article; articles standing alone get no group, as before."""
    for table in _RENAMED_TABLES:
        op.alter_column(table, "story_update_id", new_column_name="item_id")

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
    op.create_index(
        op.f("ix_news_group_entries_news_entry_id"),
        "news_group_entries",
        ["news_entry_id"],
    )
    op.execute(
        """
        INSERT INTO news_groups (id, title, tag_id, created_at)
        SELECT u.id, coalesce(u.headline, min(e.title)), u.tag_id, u.created_at
        FROM story_updates u
        JOIN news_entries e ON e.story_update_id = u.id
        GROUP BY u.id
        HAVING count(*) > 1
        """
    )
    op.execute(
        """
        INSERT INTO news_group_entries (news_group_id, news_entry_id)
        SELECT e.story_update_id, e.id
        FROM news_entries e
        JOIN news_groups g ON g.id = e.story_update_id
        """
    )
