"""drop briefing tables

Removes the Briefing (KER-237): `user_briefing_items`, `user_briefings`,
the `briefingtier` enum, and `story_candidates`, the 72-hour candidate set
only the Briefing read. Top stories keeps `top_story_candidates`. The
`briefing` value of `readereventsource` stays: past reader events carry it.

Revision ID: a3c7e1f9b5d2
Revises: e5b2c9d7f3a1
Create Date: 2026-11-29 12:00:00.000000

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a3c7e1f9b5d2"
down_revision: str | Sequence[str] | None = "e5b2c9d7f3a1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_table("user_briefing_items")
    sa.Enum(name="briefingtier").drop(op.get_bind(), checkfirst=True)
    op.drop_table("user_briefings")
    op.drop_table("story_candidates")


def downgrade() -> None:
    """Downgrade schema: the empty tables, as they were before."""
    op.create_table(
        "story_candidates",
        sa.Column("story_update_id", sa.String(length=36), nullable=False),
        sa.Column("candidate_id", sa.String(length=36), nullable=False),
        sa.Column("tag_id", sa.String(length=36), nullable=False),
        sa.Column("publisher_count", sa.Integer(), nullable=False),
        sa.Column("importance", sa.Float(), nullable=False),
        sa.Column("also_only", sa.Boolean(), nullable=False),
        sa.Column("earliest_entry_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("latest_entry_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("story_id", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("story_update_id"),
    )
    op.create_index(
        "ix_story_candidates_candidate_id",
        "story_candidates",
        ["candidate_id"],
        unique=False,
    )
    op.create_table(
        "user_briefings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column(
            "user_id", fastapi_users_db_sqlalchemy.generics.GUID(), nullable=False
        ),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_user_briefings_user_id", "user_briefings", ["user_id"], unique=False
    )
    op.create_index(
        "uq_user_briefings_one_draft_per_user",
        "user_briefings",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("opened_at IS NULL"),
    )
    op.create_table(
        "user_briefing_items",
        sa.Column("briefing_id", sa.String(length=36), nullable=False),
        sa.Column("candidate_id", sa.String(length=36), nullable=False),
        sa.Column(
            "merged_item_ids", postgresql.ARRAY(sa.String(length=36)), nullable=False
        ),
        sa.Column(
            "tier",
            sa.Enum("lead", "topics", "world", "also", "none", name="briefingtier"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=True),
        sa.Column("affinity", sa.Float(), nullable=False),
        sa.Column("importance", sa.Float(), nullable=False),
        sa.Column("publisher_count", sa.Integer(), nullable=False),
        sa.Column("matched", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("why", sa.Text(), nullable=True),
        sa.Column("is_new", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["briefing_id"], ["user_briefings.id"], ondelete="cascade"
        ),
        sa.PrimaryKeyConstraint("briefing_id", "candidate_id"),
    )
