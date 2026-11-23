"""add user entity preferences table

Revision ID: e5b9d1f3a7c4
Revises: d8e2f4a6b1c3
Create Date: 2026-11-23 23:30:00.000000

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5b9d1f3a7c4"
down_revision: str | Sequence[str] | None = "d8e2f4a6b1c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # op.create_table with an Enum column auto-creates the `entityrule` type.
    op.create_table(
        "user_entity_preferences",
        sa.Column(
            "user_id", fastapi_users_db_sqlalchemy.generics.GUID(), nullable=False
        ),
        sa.Column("entity_id", sa.String(length=36), nullable=False),
        sa.Column(
            "rule",
            sa.Enum("follow", "less", "mute", name="entityrule"),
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
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("user_id", "entity_id"),
    )
    op.create_index(
        "ix_user_entity_preferences_entity_id",
        "user_entity_preferences",
        ["entity_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_user_entity_preferences_entity_id", table_name="user_entity_preferences"
    )
    op.drop_table("user_entity_preferences")
    # op.drop_table does not drop the enum type it created.
    sa.Enum(name="entityrule").drop(op.get_bind(), checkfirst=True)
