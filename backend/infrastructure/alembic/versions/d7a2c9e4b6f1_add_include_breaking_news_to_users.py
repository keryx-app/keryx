"""add include_breaking_news to users

Adds `users.include_breaking_news`, the "Include breaking news" feed
setting (KER-262). On for every existing reader and for new signups.

Revision ID: d7a2c9e4b6f1
Revises: c5e1a8d3f7b2
Create Date: 2026-12-01 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d7a2c9e4b6f1"
down_revision: str | Sequence[str] | None = "c5e1a8d3f7b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users",
        sa.Column(
            "include_breaking_news",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "include_breaking_news")
