"""move story texts onto story updates

Adds `summary`, `summary_generated_at` and `summary_failed_at` to
`story_updates`, copies each `story_texts` row onto the update with the same
id (KER-224; the ids already match), and drops `story_texts`. A copied
headline only fills an update that has none, so headlines written by
grouping and update assignment win.

Revision ID: d4f1a8c3e7b2
Revises: c2e8f4a6b9d1
Create Date: 2026-11-28 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4f1a8c3e7b2"
down_revision: str | Sequence[str] | None = "c2e8f4a6b9d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("story_updates", sa.Column("summary", sa.Text(), nullable=True))
    op.add_column(
        "story_updates",
        sa.Column("summary_generated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "story_updates",
        sa.Column("summary_failed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        """
        UPDATE story_updates u
        SET headline = coalesce(u.headline, t.headline),
            summary = t.summary,
            summary_generated_at = t.generated_at,
            summary_failed_at = t.failed_at
        FROM story_texts t
        WHERE t.item_id = u.id
        """
    )
    op.drop_table("story_texts")


def downgrade() -> None:
    """Downgrade schema."""
    op.create_table(
        "story_texts",
        sa.Column("item_id", sa.String(length=36), nullable=False),
        sa.Column("headline", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("publisher_count", sa.Integer(), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("item_id"),
    )
    op.execute(
        """
        INSERT INTO story_texts (item_id, headline, summary, generated_at, failed_at)
        SELECT id, headline, summary, summary_generated_at, summary_failed_at
        FROM story_updates
        WHERE summary IS NOT NULL OR summary_failed_at IS NOT NULL
        """
    )
    op.drop_column("story_updates", "summary_failed_at")
    op.drop_column("story_updates", "summary_generated_at")
    op.drop_column("story_updates", "summary")
