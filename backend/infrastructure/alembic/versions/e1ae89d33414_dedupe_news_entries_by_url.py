"""dedupe news entries by url

Revision ID: e1ae89d33414
Revises: af38c76ca583
Create Date: 2026-09-02 20:02:10.006112

Makes `url` the dedup key for news entries. Feeds re-publish an article
with a changed <guid> (BBC bumps a `#N` fragment every edit) but a stable
<link>, so the old guid-based unique constraint let the same article in
many times. Merges the duplicate groups already in the table (rows
sharing a `url`) down to the earliest-ingested row, then swaps the unique
constraint from `external_id` to `url`.

The merge folds each losing row into the survivor:
  - votes: at most one per (survivor, user) -- an existing survivor vote
    wins, otherwise the newest loser vote is moved over;
  - entities: the union of every row's entities (entities are many-per-
    entry by design);
  - tags: an entry carries AT MOST ONE tag (see
    api.domains.ranking.crud.scoring.build_news_score_expression, which reads it as a
    scalar subquery). The survivor keeps its own tag; only if it has none
    does it adopt one from the newest tagged loser.

A trailing defensive step collapses any entry that still has more than one
tag -- e.g. a database where an earlier version of this migration unioned
loser tags onto the survivor.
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
    # Votes: move at most one loser vote per (survivor, user) onto the
    # survivor, and only when that user has not already voted on it. The
    # single-row subquery keeps two loser votes from the same user from
    # both landing on the survivor and tripping uq_votes_user_id_news_entry_id.
    """
    UPDATE votes v
    SET news_entry_id = m.survivor_id
    FROM _dupe_map m
    WHERE v.news_entry_id = m.loser_id
      AND NOT EXISTS (
          SELECT 1 FROM votes sv
          WHERE sv.news_entry_id = m.survivor_id AND sv.user_id = v.user_id
      )
      AND v.id = (
          SELECT lv.id
          FROM votes lv
          JOIN _dupe_map lm ON lv.news_entry_id = lm.loser_id
          WHERE lm.survivor_id = m.survivor_id AND lv.user_id = v.user_id
          ORDER BY lv.created_at DESC, lv.id
          LIMIT 1
      )
    """,
    "DELETE FROM votes v USING _dupe_map m WHERE v.news_entry_id = m.loser_id",
    # Entities: union every loser's entities onto the survivor.
    """
    INSERT INTO news_entry_entities (news_entry_id, entity_id)
    SELECT DISTINCT m.survivor_id, e.entity_id
    FROM news_entry_entities e JOIN _dupe_map m ON e.news_entry_id = m.loser_id
    ON CONFLICT DO NOTHING
    """,
    """
    DELETE FROM news_entry_entities e USING _dupe_map m
    WHERE e.news_entry_id = m.loser_id
    """,
    # Tags: an entry has at most one. Adopt a loser's tag only when the
    # survivor has none of its own, taking it from the newest tagged loser.
    """
    INSERT INTO news_entry_tags (news_entry_id, tag_id)
    SELECT DISTINCT ON (m.survivor_id) m.survivor_id, lt.tag_id
    FROM _dupe_map m
    JOIN news_entry_tags lt ON lt.news_entry_id = m.loser_id
    JOIN news_entries loser ON loser.id = m.loser_id
    WHERE NOT EXISTS (
        SELECT 1 FROM news_entry_tags st WHERE st.news_entry_id = m.survivor_id
    )
    ORDER BY m.survivor_id, loser.ingested_at DESC, lt.tag_id
    ON CONFLICT DO NOTHING
    """,
    """
    DELETE FROM news_entry_tags t USING _dupe_map m
    WHERE t.news_entry_id = m.loser_id
    """,
    "DELETE FROM news_entries ne USING _dupe_map m WHERE ne.id = m.loser_id",
    # Defensive: collapse any entry that still carries more than one tag
    # (e.g. a database migrated by an earlier version of this file that
    # unioned loser tags). Keeps the lexicographically-first tag_id.
    """
    DELETE FROM news_entry_tags net
    USING (
        SELECT news_entry_id, min(tag_id) AS keep_tag
        FROM news_entry_tags
        GROUP BY news_entry_id
        HAVING count(*) > 1
    ) dup
    WHERE net.news_entry_id = dup.news_entry_id
      AND net.tag_id <> dup.keep_tag
    """,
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
