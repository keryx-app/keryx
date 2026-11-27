"""add stories and story updates

Creates `stories` and `story_updates`, adds `news_entries.story_update_id`,
and mirrors today's groups into them 1:1 (KER-217): each news group with
members becomes one story with one update, both keeping the group's id, and
each tagged entry outside a group becomes a story with one update keeping
the entry's id. Update ids therefore equal the existing feed item keys.

Revision ID: a7c3e9d1b5f2
Revises: b4d8f2a6c1e3
Create Date: 2026-11-27 21:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7c3e9d1b5f2"
down_revision: str | Sequence[str] | None = "b4d8f2a6c1e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "stories",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(), nullable=True),
        sa.Column("tag_id", sa.String(length=36), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_activity_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_stories_tag_id"), "stories", ["tag_id"])
    op.create_index(
        op.f("ix_stories_last_activity_at"), "stories", ["last_activity_at"]
    )

    op.create_table(
        "story_updates",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("story_id", sa.String(length=36), nullable=False),
        sa.Column("tag_id", sa.String(length=36), nullable=False),
        sa.Column("headline", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "first_entry_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "latest_entry_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["story_id"], ["stories.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_story_updates_story_id"), "story_updates", ["story_id"])
    op.create_index(op.f("ix_story_updates_tag_id"), "story_updates", ["tag_id"])

    op.add_column(
        "news_entries",
        sa.Column("story_update_id", sa.String(length=36), nullable=True),
    )
    op.create_foreign_key(
        op.f("news_entries_story_update_id_fkey"),
        "news_entries",
        "story_updates",
        ["story_update_id"],
        ["id"],
        ondelete="set null",
    )
    op.create_index(
        op.f("ix_news_entries_story_update_id"), "news_entries", ["story_update_id"]
    )

    # Groups -> one story + one update each, keeping the group's id.
    op.execute(
        """
        INSERT INTO stories (id, title, tag_id, created_at, last_activity_at)
        SELECT g.id, NULL, g.tag_id, g.created_at, max(e.date)
        FROM news_groups g
        JOIN news_group_entries ge ON ge.news_group_id = g.id
        JOIN news_entries e ON e.id = ge.news_entry_id
        GROUP BY g.id
        """
    )
    op.execute(
        """
        INSERT INTO story_updates (
            id, story_id, tag_id, headline, created_at,
            first_entry_at, latest_entry_at
        )
        SELECT g.id, g.id, g.tag_id, g.title, g.created_at, min(e.date), max(e.date)
        FROM news_groups g
        JOIN news_group_entries ge ON ge.news_group_id = g.id
        JOIN news_entries e ON e.id = ge.news_entry_id
        GROUP BY g.id
        """
    )
    op.execute(
        """
        UPDATE news_entries e
        SET story_update_id = ge.news_group_id
        FROM news_group_entries ge
        WHERE ge.news_entry_id = e.id
        """
    )

    # Tagged entries outside any group -> a story of their own, keeping the
    # entry's id.
    op.execute(
        """
        INSERT INTO stories (id, title, tag_id, created_at, last_activity_at)
        SELECT DISTINCT ON (e.id) e.id, NULL, t.tag_id, e.ingested_at, e.date
        FROM news_entries e
        JOIN news_entry_tags t ON t.news_entry_id = e.id
        WHERE NOT EXISTS (
            SELECT 1 FROM news_group_entries ge WHERE ge.news_entry_id = e.id
        )
        ORDER BY e.id, t.tag_id
        """
    )
    op.execute(
        """
        INSERT INTO story_updates (
            id, story_id, tag_id, headline, created_at,
            first_entry_at, latest_entry_at
        )
        SELECT s.id, s.id, s.tag_id, NULL, s.created_at,
               s.last_activity_at, s.last_activity_at
        FROM stories s
        WHERE NOT EXISTS (SELECT 1 FROM news_groups g WHERE g.id = s.id)
        """
    )
    op.execute(
        """
        UPDATE news_entries e
        SET story_update_id = e.id
        WHERE e.story_update_id IS NULL
          AND EXISTS (SELECT 1 FROM story_updates u WHERE u.id = e.id)
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_news_entries_story_update_id"), table_name="news_entries")
    op.drop_constraint(
        op.f("news_entries_story_update_id_fkey"), "news_entries", type_="foreignkey"
    )
    op.drop_column("news_entries", "story_update_id")
    op.drop_index(op.f("ix_story_updates_tag_id"), table_name="story_updates")
    op.drop_index(op.f("ix_story_updates_story_id"), table_name="story_updates")
    op.drop_table("story_updates")
    op.drop_index(op.f("ix_stories_last_activity_at"), table_name="stories")
    op.drop_index(op.f("ix_stories_tag_id"), table_name="stories")
    op.drop_table("stories")
