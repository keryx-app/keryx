"""add region tables

Revision ID: f81aa7638e24
Revises: 31f60e7aff98
Create Date: 2026-10-06 22:41:24.505927

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f81aa7638e24"
down_revision: str | Sequence[str] | None = "31f60e7aff98"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # op.create_table with an Enum column auto-creates the Postgres enum
    # type (unlike op.add_column -- see migration 711c1e4a509d).
    op.create_table(
        "regions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("country", "bloc", "broad_region", "global", name="regionkind"),
            nullable=False,
        ),
        sa.Column("parent_id", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(["parent_id"], ["regions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "news_entry_regions",
        sa.Column("news_entry_id", sa.String(length=36), nullable=False),
        sa.Column("region_id", sa.String(length=36), nullable=False),
        sa.Column(
            "role",
            sa.Enum("subject", "involved", "mentioned", name="regionrole"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["news_entry_id"], ["news_entries.id"]),
        sa.ForeignKeyConstraint(["region_id"], ["regions.id"]),
        sa.PrimaryKeyConstraint("news_entry_id", "region_id"),
    )
    op.create_index(
        op.f("ix_news_entry_regions_region_id"),
        "news_entry_regions",
        ["region_id"],
        unique=False,
    )
    op.create_table(
        "selected_regions",
        sa.Column("region_id", sa.String(length=36), nullable=False),
        sa.Column(
            "user_id", fastapi_users_db_sqlalchemy.generics.GUID(), nullable=False
        ),
        sa.Column(
            "preference",
            sa.Enum("fewer", "normal", "priority", name="regionpreference"),
            nullable=False,
            server_default="normal",
        ),
        sa.ForeignKeyConstraint(["region_id"], ["regions.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("region_id", "user_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("selected_regions")
    op.drop_index(
        op.f("ix_news_entry_regions_region_id"), table_name="news_entry_regions"
    )
    op.drop_table("news_entry_regions")
    op.drop_table("regions")
    # op.drop_table does not drop the enum types it created -- see the same
    # pattern in migration af38c76ca583 for `votetype`.
    sa.Enum(name="regionpreference").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="regionrole").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="regionkind").drop(op.get_bind(), checkfirst=True)
