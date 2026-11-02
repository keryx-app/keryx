"""add subscriptions table

Revision ID: c4d8a1f2b3e5
Revises: a7c2e5d91b03
Create Date: 2026-11-02 00:00:00.000000

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4d8a1f2b3e5"
down_revision: str | Sequence[str] | None = "a7c2e5d91b03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column(
            "user_id", fastapi_users_db_sqlalchemy.generics.GUID(), nullable=False
        ),
        sa.Column(
            "plan",
            sa.Enum("free", name="plan"),
            server_default="free",
            nullable=False,
        ),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    # Every user that existed before this migration starts on the free plan.
    op.execute(
        "INSERT INTO subscriptions (id, user_id, plan) "
        "SELECT gen_random_uuid()::text, id, 'free' FROM users"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("subscriptions")
    sa.Enum(name="plan").drop(op.get_bind(), checkfirst=True)
