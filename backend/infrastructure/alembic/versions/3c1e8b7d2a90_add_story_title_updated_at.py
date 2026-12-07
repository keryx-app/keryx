"""add story title_updated_at

Revision ID: 3c1e8b7d2a90
Revises: f9af977aa1b8
Create Date: 2026-12-07 23:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3c1e8b7d2a90"
down_revision: str | Sequence[str] | None = "f9af977aa1b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "stories",
        sa.Column("title_updated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("stories", "title_updated_at")
