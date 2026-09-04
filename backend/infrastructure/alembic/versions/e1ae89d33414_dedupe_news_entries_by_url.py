"""dedupe news entries by url

Revision ID: e1ae89d33414
Revises: af38c76ca583
Create Date: 2026-09-02 20:02:10.006112

Makes `url` the dedup key for news entries. Feeds re-publish an article
with a changed <guid> (BBC bumps a `#N` fragment every edit) but a stable
<link>, so the old guid-based unique constraint let the same article in
many times. Merges the duplicate groups already in the table (rows
sharing a `url`) down to the earliest-ingested row -- re-pointing its
votes / tag links / entity links -- then swaps the unique constraint from
`external_id` to `url`.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e1ae89d33414"
down_revision: str | Sequence[str] | None = "af38c76ca583"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Each statement runs on the same connection Alembic holds for the whole
# migration, so the TEMP TABLE created first is visible to the rest.
_MERGE_STATEMENTS = [
    """
    CREATE TEMP TABLE _dupe_map ON COMMIT DROP AS
    SELECT ne.id AS loser_id, s.survivor_id
    FROM news_entries ne
    JOIN (
        SELECT url, (array_agg(id ORDER BY ingested_at, id))[1] AS survivor_id
        FROM news_entries
        GROUP BY url
        HAVING count(*) > 1
    ) s ON ne.url = s.url
    WHERE ne.id <> s.survivor_id
    """,
    # Move votes to the survivor, unless that user already voted on it.
    """
    UPDATE votes v
    SET news_entry_id = m.survivor_id
    FROM _dupe_map m
    WHERE v.news_entry_id = m.loser_id
      AND NOT EXISTS (
          SELECT 1 FROM votes v2
          WHERE v2.news_entry_id = m.survivor_id AND v2.user_id = v.user_id
      )
    """,
    "DELETE FROM votes v USING _dupe_map m WHERE v.news_entry_id = m.loser_id",
    """
    INSERT INTO news_entry_tags (news_entry_id, tag_id)
    SELECT m.survivor_id, t.tag_id
    FROM news_entry_tags t JOIN _dupe_map m ON t.news_entry_id = m.loser_id
    ON CONFLICT DO NOTHING
    """,
    """
    DELETE FROM news_entry_tags t USING _dupe_map m
    WHERE t.news_entry_id = m.loser_id
    """,
    """
    INSERT INTO news_entry_entities (news_entry_id, entity_id)
    SELECT m.survivor_id, e.entity_id
    FROM news_entry_entities e JOIN _dupe_map m ON e.news_entry_id = m.loser_id
    ON CONFLICT DO NOTHING
    """,
    """
    DELETE FROM news_entry_entities e USING _dupe_map m
    WHERE e.news_entry_id = m.loser_id
    """,
    "DELETE FROM news_entries ne USING _dupe_map m WHERE ne.id = m.loser_id",
]


def upgrade() -> None:
    """Upgrade schema."""
    for statement in _MERGE_STATEMENTS:
        op.execute(statement)

    op.drop_constraint("uq_news_entries_external_id", "news_entries", type_="unique")
    op.create_unique_constraint("uq_news_entries_url", "news_entries", ["url"])


def downgrade() -> None:
    """Downgrade schema.

    The duplicate-group merges done in `upgrade()` are NOT reversible --
    deleted rows and re-pointed votes/tags stay as they are. This only
    restores the constraint shape, and will raise if a genuine
    `external_id` collision now exists (it never should: `external_id`
    values were always distinct, that was the bug).
    """
    op.drop_constraint("uq_news_entries_url", "news_entries", type_="unique")
    op.create_unique_constraint(
        "uq_news_entries_external_id", "news_entries", ["external_id"]
    )
