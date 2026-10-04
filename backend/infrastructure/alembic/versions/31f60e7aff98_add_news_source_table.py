"""add_news_source_table

Revision ID: 31f60e7aff98
Revises: fd87c45ee6f7
Create Date: 2026-10-04 09:53:16.815315

"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "31f60e7aff98"
down_revision: str | Sequence[str] | None = "fd87c45ee6f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# The 17 reviewed publishers, covering all 38 feeds confirmed to exist in
# production (not just the 29 committed to data/news_feeds.json -- 9 feeds
# were added straight to production, e.g. via POST /admin/news-feeds,
# without the seed data ever being updated to match). is_paywalled is false
# for all of them -- flipped manually per-publisher later, once reviewed.
_SOURCE_NAMES: list[str] = [
    "BBC",
    "The New York Times",
    "Financial Times",
    "The Wall Street Journal",
    "Formula 1",
    "TechCrunch",
    "Wired",
    "The Verge",
    "European Parliament",
    "The Guardian",
    "ESPN",
    "Euronews",
    "Euractiv",
    "France 24",
    "Politico",
    "TLDR News",
    "Bellingcat",
    # Catch-all for any feed whose name isn't in the mapping below -- e.g. one
    # added to production after this migration was written. Without this,
    # such a feed would be left with a null news_source_id and the NOT NULL
    # step at the end of this migration would fail outright.
    "Unknown",
]

# Every existing news_feeds.name -> the NewsSource.name it belongs to.
# Names must match production exactly (confirmed against the real
# news_feeds table, not guessed) -- a mismatch here leaves that row's
# news_source_id null and makes this migration's own NOT NULL step fail.
_FEED_NAME_TO_SOURCE_NAME: dict[str, str] = {
    "BBC News - World": "BBC",
    "BBC Sport": "BBC",
    "New York Times - Politics": "The New York Times",
    "Financial Times - International": "Financial Times",
    "Wall Street Journal - Business": "The Wall Street Journal",
    "Formula 1 - Latest News": "Formula 1",
    "TechCrunch": "TechCrunch",
    "Wired": "Wired",
    "The Verge": "The Verge",
    "European Parliament News": "European Parliament",
    "The Guardian - Sports": "The Guardian",
    "The Guardian - World": "The Guardian",
    "The Guardian - Europe": "The Guardian",
    "The Guardian - US News": "The Guardian",
    "The Guardian - Americas": "The Guardian",
    "The Guardian - Asia": "The Guardian",
    "The Guardian - Australia": "The Guardian",
    "The Guardian - Middle East": "The Guardian",
    "The Guardian - Africa": "The Guardian",
    "ESPN Top Headlines": "ESPN",
    "ESPN Football News": "ESPN",
    "ESPN NBA": "ESPN",
    "Euronews - World": "Euronews",
    "Euronews - Europe": "Euronews",
    "Euronews - Culture": "Euronews",
    "Euronews - No Comment": "Euronews",
    "Euronews - Sport": "Euronews",
    "Euronews - Travel": "Euronews",
    "Euronews - Next": "Euronews",
    "Euractiv - Politics": "Euractiv",
    "France 24 - Earth": "France 24",
    "France 24 - Business/Tech": "France 24",
    "France 24 - Health": "France 24",
    "France 24 - Sports": "France 24",
    "France 24 - Culture": "France 24",
    "Politico.eu": "Politico",
    "TLDR News": "TLDR News",
    "bellingcat": "Bellingcat",
}


def upgrade() -> None:
    """Add `news_sources` and link every existing feed to one.

    `news_feeds.news_source_id` starts nullable so the backfill below can
    populate it per-row -- a NOT NULL column can't be added directly to a
    table that already has rows. Once every row has a value, the column is
    tightened to NOT NULL and the FK constraint is added.
    """
    op.create_table(
        "news_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("is_paywalled", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.add_column(
        "news_feeds",
        sa.Column("news_source_id", sa.String(length=36), nullable=True),
    )

    connection = op.get_bind()
    source_ids = {name: str(uuid.uuid4()) for name in _SOURCE_NAMES}
    connection.execute(
        sa.text(
            "INSERT INTO news_sources (id, name, is_paywalled)"
            " VALUES (:id, :name, false)"
        ),
        [{"id": source_ids[name], "name": name} for name in _SOURCE_NAMES],
    )
    for feed_name, source_name in _FEED_NAME_TO_SOURCE_NAME.items():
        connection.execute(
            sa.text(
                "UPDATE news_feeds SET news_source_id = :source_id"
                " WHERE name = :feed_name"
            ),
            {"source_id": source_ids[source_name], "feed_name": feed_name},
        )
    connection.execute(
        sa.text(
            "UPDATE news_feeds SET news_source_id = :source_id"
            " WHERE news_source_id IS NULL"
        ),
        {"source_id": source_ids["Unknown"]},
    )

    op.alter_column("news_feeds", "news_source_id", nullable=False)
    op.create_foreign_key(
        "fk_news_feeds_news_source_id_news_sources",
        "news_feeds",
        "news_sources",
        ["news_source_id"],
        ["id"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "fk_news_feeds_news_source_id_news_sources", "news_feeds", type_="foreignkey"
    )
    op.drop_column("news_feeds", "news_source_id")
    op.drop_table("news_sources")
