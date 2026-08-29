"""add votes table

Revision ID: af38c76ca583
Revises: 6152733c8130
Create Date: 2026-08-30 00:22:45.223125

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "af38c76ca583"
down_revision: str | Sequence[str] | None = "6152733c8130"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # op.create_table with an Enum column auto-creates the Postgres enum
    # type (unlike op.add_column -- see migration 711c1e4a509d). The values
    # are the lowercase enum *values*, matching the model column's
    # values_callable.
    op.create_table(
        "votes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column(
            "user_id", fastapi_users_db_sqlalchemy.generics.GUID(), nullable=False
        ),
        sa.Column("news_entry_id", sa.String(length=36), nullable=False),
        sa.Column(
            "vote_type",
            sa.Enum("upvote", "downvote", name="votetype"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(
            ["news_entry_id"], ["news_entries.id"], ondelete="cascade"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "news_entry_id", name="uq_votes_user_id_news_entry_id"
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("votes")
    # op.drop_table does not drop the enum type it created -- see the same
    # pattern in migration 40fabe036f36 for `feedtype`.
    sa.Enum(name="votetype").drop(op.get_bind(), checkfirst=True)
