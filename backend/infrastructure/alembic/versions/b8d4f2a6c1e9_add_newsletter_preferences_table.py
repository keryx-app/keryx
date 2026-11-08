"""add newsletter preferences table

Revision ID: b8d4f2a6c1e9
Revises: e3a7c91d4b26
Create Date: 2026-11-08 00:00:00.000000

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b8d4f2a6c1e9"
down_revision: str | Sequence[str] | None = "e3a7c91d4b26"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "newsletter_preferences",
        sa.Column(
            "user_id", fastapi_users_db_sqlalchemy.generics.GUID(), nullable=False
        ),
        sa.Column(
            "frequency",
            sa.Enum("daily", "weekly", name="newsletterfrequency"),
            nullable=False,
        ),
        sa.Column("send_hour", sa.SmallInteger(), nullable=False),
        sa.Column(
            "weekday",
            sa.Enum(
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
                "sunday",
                name="weekday",
            ),
            nullable=True,
        ),
        sa.Column("timezone", sa.String(), nullable=False),
        sa.Column("next_send_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "send_hour BETWEEN 0 AND 23",
            name="ck_newsletter_preferences_send_hour_range",
        ),
        sa.CheckConstraint(
            "(frequency = 'weekly') = (weekday IS NOT NULL)",
            name="ck_newsletter_preferences_weekday_iff_weekly",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_index(
        op.f("ix_newsletter_preferences_next_send_at"),
        "newsletter_preferences",
        ["next_send_at"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_newsletter_preferences_next_send_at"),
        table_name="newsletter_preferences",
    )
    op.drop_table("newsletter_preferences")
    sa.Enum(name="weekday").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="newsletterfrequency").drop(op.get_bind(), checkfirst=True)
