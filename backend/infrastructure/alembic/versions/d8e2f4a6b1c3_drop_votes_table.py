"""drop votes table

Revision ID: d8e2f4a6b1c3
Revises: c3a7e1f9b5d2
Create Date: 2026-11-23 22:00:00.000000

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d8e2f4a6b1c3"
down_revision: str | Sequence[str] | None = "c3a7e1f9b5d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Fail the pre-deploy migration fast instead of queueing every feed query
    # behind a long ingestion transaction while waiting for the ACCESS EXCLUSIVE locks.
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_table("votes")
    # op.drop_table does not drop the enum type -- see af38c76ca583.
    sa.Enum(name="votetype").drop(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    """Downgrade schema. Recreates the table as af38c76ca583 created it;
    the rows are gone for good."""
    # op.create_table with an Enum column auto-creates the `votetype` type.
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
