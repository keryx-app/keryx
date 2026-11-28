"""add story redirects

Records where a merged or emptied story went, so the story page can send an
old link on to it (KER-229).

Revision ID: f7c4a2e9d1b6
Revises: e5b2c9d7f3a1
Create Date: 2026-11-28 16:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f7c4a2e9d1b6"
down_revision: str | Sequence[str] | None = "e5b2c9d7f3a1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "story_redirects",
        sa.Column("story_id", sa.String(length=36), nullable=False),
        sa.Column("target_story_id", sa.String(length=36), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("story_id"),
    )
    op.create_index(
        op.f("ix_story_redirects_target_story_id"),
        "story_redirects",
        ["target_story_id"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_story_redirects_target_story_id"), table_name="story_redirects"
    )
    op.drop_table("story_redirects")
