"""add user entity signals table

Revision ID: f3a8c5d1e9b2
Revises: a7c3e1f9d2b4
Create Date: 2026-11-25 09:00:00.000000

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3a8c5d1e9b2"
down_revision: str | Sequence[str] | None = "a7c3e1f9d2b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "user_entity_signals",
        sa.Column(
            "user_id", fastapi_users_db_sqlalchemy.generics.GUID(), nullable=False
        ),
        sa.Column("entity_id", sa.String(length=36), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("weight > 0", name="ck_user_entity_signals_weight_positive"),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="cascade"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("user_id", "entity_id"),
    )
    op.create_index(
        "ix_user_entity_signals_entity_id",
        "user_entity_signals",
        ["entity_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_user_entity_signals_entity_id", table_name="user_entity_signals")
    op.drop_table("user_entity_signals")
