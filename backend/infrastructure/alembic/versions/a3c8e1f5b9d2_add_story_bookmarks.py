"""add story bookmarks

Adds `story_bookmarks`: one row per reader and saved story, with when it
was saved and when the reader last opened it (KER-240). No backfill.

Revision ID: a3c8e1f5b9d2
Revises: a3c7e1f9b5d2
Create Date: 2026-11-29 12:00:00.000000

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3c8e1f5b9d2"
down_revision: str | Sequence[str] | None = "a3c7e1f9b5d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "story_bookmarks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column(
            "user_id", fastapi_users_db_sqlalchemy.generics.GUID(), nullable=False
        ),
        sa.Column("story_id", sa.String(length=36), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["story_id"], ["stories.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "story_id", name="uq_story_bookmarks_user_id_story_id"
        ),
    )
    op.create_index(
        op.f("ix_story_bookmarks_story_id"), "story_bookmarks", ["story_id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_story_bookmarks_story_id"), table_name="story_bookmarks")
    op.drop_table("story_bookmarks")
