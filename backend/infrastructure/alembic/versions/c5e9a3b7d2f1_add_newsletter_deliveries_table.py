"""add newsletter deliveries table

Revision ID: c5e9a3b7d2f1
Revises: b8d4f2a6c1e9
Create Date: 2026-11-08 00:00:00.000000

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5e9a3b7d2f1"
down_revision: str | Sequence[str] | None = "b8d4f2a6c1e9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "newsletter_deliveries",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column(
            "user_id", fastapi_users_db_sqlalchemy.generics.GUID(), nullable=False
        ),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("summary_id", sa.String(length=36), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "sent",
                "skipped",
                "failed",
                name="newsletterdeliverystatus",
            ),
            nullable=False,
        ),
        sa.Column("resend_id", sa.String(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["summary_id"], ["summaries.id"], ondelete="set null"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "scheduled_for",
            name="uq_newsletter_deliveries_user_id_scheduled_for",
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("newsletter_deliveries")
    sa.Enum(name="newsletterdeliverystatus").drop(op.get_bind(), checkfirst=True)
