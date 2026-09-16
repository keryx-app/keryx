"""add content to news entries

Revision ID: b7c4e9a2f1d8
Revises: d3f7a2b91c04
Create Date: 2026-09-16 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7c4e9a2f1d8"
down_revision: str | Sequence[str] | None = "d3f7a2b91c04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Nullable, no server default and no backfill: pre-existing rows simply
    # have no extracted content, same as an entry extraction later fails
    # for (blocked, unparsable) -- see
    # docs/superpowers/specs/2026-09-16-article-content-extraction-design.md.
    op.add_column(
        "news_entries",
        sa.Column("content", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("news_entries", "content")
