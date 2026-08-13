"""add classification status and model to news entries

Revision ID: 37a08c528c93
Revises: d70c22a4fe40
Create Date: 2026-08-13 22:05:40.205600

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "37a08c528c93"
down_revision: str | Sequence[str] | None = "d70c22a4fe40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Unlike op.create_table, op.add_column does not auto-create a Postgres
    # enum type for an Enum column -- it must be created explicitly first,
    # or the ALTER TABLE below fails with "type classificationstatus does
    # not exist".
    classification_status_enum = sa.Enum(
        "pending",
        "classified",
        "uncategorized",
        "failed",
        name="classificationstatus",
    )
    classification_status_enum.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "news_entries",
        sa.Column(
            "classification_status",
            classification_status_enum,
            nullable=False,
            server_default="pending",
        ),
    )
    op.add_column(
        "news_entries",
        sa.Column("classification_model", sa.String(), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("news_entries", "classification_model")
    op.drop_column("news_entries", "classification_status")
    sa.Enum(name="classificationstatus").drop(op.get_bind(), checkfirst=True)
