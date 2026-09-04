"""add has_completed_onboarding to users

Revision ID: d3f7a2b91c04
Revises: e1ae89d33414
Create Date: 2026-09-04 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d3f7a2b91c04"
down_revision: str | Sequence[str] | None = "e1ae89d33414"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add `users.has_completed_onboarding`.

    The column defaults to `false` server-side so the row fastapi-users
    inserts on registration starts un-onboarded. Every existing user is
    backfilled to `true`: they predate the onboarding page and must not be
    forced through it on their next login.
    """
    op.add_column(
        "users",
        sa.Column(
            "has_completed_onboarding",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.execute("UPDATE users SET has_completed_onboarding = true")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "has_completed_onboarding")
