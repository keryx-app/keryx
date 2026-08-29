"""add preference to selected tags

Revision ID: 711c1e4a509d
Revises: e4a1f8c2b6d3
Create Date: 2026-08-29 18:16:25.195308

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "711c1e4a509d"
down_revision: str | Sequence[str] | None = "e4a1f8c2b6d3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema.

    Adds the `preference` column, then deletes every existing `selected_tags`
    row. Pre-migration rows only carried "user subscribed to tag" meaning; the
    spec collapses all users to all-`normal`, and `normal` is stored as the
    absence of a row -- so the correct end state is an empty table. This is
    intentionally destructive and `downgrade()` cannot restore the old rows.
    """
    # op.add_column does not auto-create a Postgres enum type for an Enum
    # column -- it must be created explicitly first (see migration
    # 37a08c528c93 for the same pattern).
    tag_preference_enum = sa.Enum("muted", "normal", "priority", name="tagpreference")
    tag_preference_enum.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "selected_tags",
        sa.Column(
            "preference",
            tag_preference_enum,
            nullable=False,
            server_default="normal",
        ),
    )
    op.execute("DELETE FROM selected_tags")


def downgrade() -> None:
    """Downgrade schema. Does not (cannot) restore the deleted rows."""
    op.drop_column("selected_tags", "preference")
    sa.Enum(name="tagpreference").drop(op.get_bind(), checkfirst=True)
