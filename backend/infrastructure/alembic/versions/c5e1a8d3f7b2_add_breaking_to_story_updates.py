"""add breaking to story updates

Adds `story_updates.is_breaking` and `story_updates.breaking_checked_at`
(KER-261). Existing updates stay not breaking and unjudged; only updates
whose first article is under a day old are ever judged, so there's no
backfill.

Revision ID: c5e1a8d3f7b2
Revises: b4d9f2a6c1e3
Create Date: 2026-12-01 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5e1a8d3f7b2"
down_revision: str | Sequence[str] | None = "b4d9f2a6c1e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "story_updates",
        sa.Column(
            "is_breaking",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "story_updates",
        sa.Column("breaking_checked_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("story_updates", "breaking_checked_at")
    op.drop_column("story_updates", "is_breaking")
