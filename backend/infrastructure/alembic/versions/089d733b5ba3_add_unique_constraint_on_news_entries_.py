"""add unique constraint on news_entries external_id

Revision ID: 089d733b5ba3
Revises: f6941eaadaf4
Create Date: 2026-07-03 20:37:20.310740

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '089d733b5ba3'
down_revision: Union[str, Sequence[str], None] = 'f6941eaadaf4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_unique_constraint(
        "uq_news_entries_external_id", "news_entries", ["external_id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "uq_news_entries_external_id", "news_entries", type_="unique"
    )
