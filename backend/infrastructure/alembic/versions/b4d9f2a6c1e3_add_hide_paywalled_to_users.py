"""add hide_paywalled to users

Adds `users.hide_paywalled`, the saved "Hide paywalled" feed setting
(KER-267). Every existing reader starts with it off, as the old URL toggle
did.

Revision ID: b4d9f2a6c1e3
Revises: a3c8e1f5b9d2
Create Date: 2026-11-30 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b4d9f2a6c1e3"
down_revision: str | Sequence[str] | None = "a3c8e1f5b9d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users",
        sa.Column(
            "hide_paywalled",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "hide_paywalled")
