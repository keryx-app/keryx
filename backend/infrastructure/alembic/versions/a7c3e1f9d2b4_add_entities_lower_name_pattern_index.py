"""add entities lower(name) text_pattern_ops index for prefix search

Revision ID: a7c3e1f9d2b4
Revises: e5b9d1f3a7c4
Create Date: 2026-11-25 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7c3e1f9d2b4"
down_revision: str | Sequence[str] | None = "e5b9d1f3a7c4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema.

    `GET /entities?q=` matches `lower(name) LIKE 'q%'`. The databases use a
    non-C collation (en_US.utf8), so the existing `uq_entities_lower_name`
    btree can't serve a LIKE prefix. An index with `text_pattern_ops` can.
    The unique index stays because it enforces case-insensitive uniqueness.
    """
    op.create_index(
        "ix_entities_lower_name_pattern",
        "entities",
        [sa.text("lower(name) text_pattern_ops")],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_entities_lower_name_pattern", table_name="entities")
