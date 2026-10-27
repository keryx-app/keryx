"""restore news entry dates pushed forward by re-ingest

Revision ID: a7c2e5d91b03
Revises: f68c4cd627c9
Create Date: 2026-10-27 12:00:00.000000

KER-117. Until this ticket, `insert_news_entries` overwrote `date` every
time an article was seen again. Feeds without a <pubDate> (formula1.com)
get "now" on every fetch, so their articles ended up dated at the last
cron run that saw them; feeds that bump <pubDate> on edits (BBC) moved
too.

On first insert `date` is never later than `ingested_at` (a past pubDate,
or "now" for feeds without one), so any row with `date > ingested_at` was
pushed forward by a later run. Clamp those back to `ingested_at`, i.e.
when we first saw the article. The original pubDate of a BBC-style
re-publish is lost, and first-seen is the closest value we still have. Rows
created before migration e4a1f8c2b6d3 (which added `ingested_at`) have that
migration's run time as `ingested_at`, so they are clamped to it rather than
to their real first-seen time, but still never later than the wrong date they
had.

Data only. The downgrade is a no-op: the overwritten dates can't be
recovered.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7c2e5d91b03"
down_revision: str | Sequence[str] | None = "f68c4cd627c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("UPDATE news_entries SET date = ingested_at WHERE date > ingested_at")


def downgrade() -> None:
    """Downgrade schema."""
