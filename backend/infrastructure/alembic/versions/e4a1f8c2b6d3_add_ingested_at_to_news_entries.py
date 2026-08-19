"""add ingested_at to news entries

Revision ID: e4a1f8c2b6d3
Revises: 37a08c528c93
Create Date: 2026-08-19 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e4a1f8c2b6d3"
down_revision: str | Sequence[str] | None = "37a08c528c93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # server_default=now() backfills every pre-existing row with the time
    # this migration ran, since there's no earlier ingestion timestamp to
    # recover. That's fine here: source-health stats are about ingestion
    # activity going forward, not a historically accurate record for rows
    # ingested before this column existed.
    op.add_column(
        "news_entries",
        sa.Column(
            "ingested_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_news_entries_ingested_at", "news_entries", ["ingested_at"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_news_entries_ingested_at", table_name="news_entries")
    op.drop_column("news_entries", "ingested_at")
