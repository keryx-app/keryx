"""add story id to story candidates

Adds `story_id` to `story_candidates` and `top_story_candidates` so the
Briefing can keep one update per story (KER-226). Nullable because both
tables are rebuilt by the next ingest run; until then old rows have none.

Revision ID: e5b2c9d7f3a1
Revises: d4f1a8c3e7b2
Create Date: 2026-11-28 14:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5b2c9d7f3a1"
down_revision: str | Sequence[str] | None = "d4f1a8c3e7b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    for table in ("story_candidates", "top_story_candidates"):
        op.add_column(table, sa.Column("story_id", sa.String(36), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    for table in ("story_candidates", "top_story_candidates"):
        op.drop_column(table, "story_id")
