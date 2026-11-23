"""add reader events table

Revision ID: c3a7e1f9b5d2
Revises: f4c7a1b9d2e6
Create Date: 2026-11-23 12:00:00.000000

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3a7e1f9b5d2"
down_revision: str | Sequence[str] | None = "f4c7a1b9d2e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # op.create_table with Enum columns auto-creates the Postgres enum types
    # (see migration af38c76ca583 for `votetype`).
    op.create_table(
        "reader_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column(
            "user_id", fastapi_users_db_sqlalchemy.generics.GUID(), nullable=False
        ),
        sa.Column(
            "kind",
            sa.Enum("open", "expand", name="readereventkind"),
            nullable=False,
        ),
        sa.Column(
            "source",
            sa.Enum(
                "feed", "bookmarks", "briefing", "top_stories", name="readereventsource"
            ),
            nullable=False,
        ),
        sa.Column("entry_id", sa.String(length=36), nullable=True),
        sa.Column("item_id", sa.String(length=36), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(kind = 'open' AND entry_id IS NOT NULL AND item_id IS NULL)"
            " OR (kind = 'expand' AND item_id IS NOT NULL AND entry_id IS NULL)",
            name="ck_reader_events_target_matches_kind",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["entry_id"], ["news_entries.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_reader_events_user_kind_target_day",
        "reader_events",
        [
            "user_id",
            "kind",
            sa.text("coalesce(entry_id, item_id)"),
            sa.text("((occurred_at AT TIME ZONE 'UTC')::date)"),
        ],
        unique=True,
    )
    op.create_index(
        "ix_reader_events_user_id_kind_occurred_at",
        "reader_events",
        ["user_id", "kind", "occurred_at"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_reader_events_user_id_kind_occurred_at", table_name="reader_events"
    )
    op.drop_index("uq_reader_events_user_kind_target_day", table_name="reader_events")
    op.drop_table("reader_events")
    # op.drop_table does not drop the enum types it created.
    sa.Enum(name="readereventsource").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="readereventkind").drop(op.get_bind(), checkfirst=True)
