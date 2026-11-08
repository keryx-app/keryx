"""add kind to summaries

Revision ID: e3a7c91d4b26
Revises: c4d8a1f2b3e5
Create Date: 2026-11-08 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e3a7c91d4b26"
down_revision: str | Sequence[str] | None = "c4d8a1f2b3e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_summary_kind = sa.Enum("on_demand", "newsletter", name="summarykind")


def upgrade() -> None:
    """Upgrade schema."""
    _summary_kind.create(op.get_bind(), checkfirst=True)
    # The server default backfills every existing row as `on_demand`.
    op.add_column(
        "summaries",
        sa.Column("kind", _summary_kind, server_default="on_demand", nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("summaries", "kind")
    _summary_kind.drop(op.get_bind(), checkfirst=True)
