"""add entity and news_entry_entities tables

Revision ID: 870223cbf537
Revises: 711c1e4a509d
Create Date: 2026-08-29 20:50:17.529247

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "870223cbf537"
down_revision: str | Sequence[str] | None = "711c1e4a509d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "entities",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "news_entry_entities",
        sa.Column("news_entry_id", sa.String(length=36), nullable=False),
        sa.Column("entity_id", sa.String(length=36), nullable=False),
        sa.ForeignKeyConstraint(
            ["entity_id"],
            ["entities.id"],
        ),
        sa.ForeignKeyConstraint(
            ["news_entry_id"],
            ["news_entries.id"],
        ),
        sa.PrimaryKeyConstraint("news_entry_id", "entity_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("news_entry_entities")
    op.drop_table("entities")
