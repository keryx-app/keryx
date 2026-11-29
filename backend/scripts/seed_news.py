"""Seed the database with a fixed set of pre-labelled news entries.

Real news entries only ever arrive via RSS ingestion (`ingest_news_entries`),
followed by an async LLM classification pass that assigns each entry's tag
(see `api.domains.news.service.tagging`). Both are non-deterministic (network-dependent,
and the classifier can leave entries untagged) and the e2e stack doesn't even
run the ingestion/classification pipeline (no `inngest`/cron-ingest service
in the e2e docker-compose profile) -- so without this script, `/news` has
nothing to show for local dev's or e2e's fixture user to select topics
against.

This script inserts entries directly (bypassing RSS/HTTP) and labels them
immediately, so a known topic always yields a known, deterministic set of
news. It reuses `insert_news_entries`' upsert-on-`url` behavior: the seed
`link`s are unique per entry (`https://example.com/e2e-seed/{slug}/{n}`), so
re-seeding refreshes each existing row's title in place rather than adding
duplicates. The date is set on first seed only (`insert_news_entries` keeps
an existing row's date), so on a long-lived dev DB the seeded entries age;
`kerykes_e2e_db` is dropped and re-seeded every run, so e2e always gets fresh
dates. The tag is re-applied on every run the same way
`seed_user.py` resets tag selections -- so re-seeding always converges to the
same state instead of layering stale tags from a previous run.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.service.feeds import list_news_feeds
from api.domains.news.types import NewsItem
from api.domains.taxonomy.crud.tags import select_tag_by_title
from api.platform.database import SessionLocal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# tag_title -> (source_name, entry_count). source_name must match an entry in
# scripts/data/news_feeds.json (seeded by seed_news_feeds.py, which must
# run before this script). One tag per tag_categories.json category is
# seeded so every category has at least one topic with news to show; Football
# and Cricket (Sports) additionally have deliberate, e2e-relied-upon counts
# (see e2e/news-topics.spec.ts):
#  - Football: more than useUserNews.ts's PAGE_SIZE (10), so selecting it
#    alone spans multiple pages and exercises infinite scroll.
#  - Cricket: fewer than PAGE_SIZE and clearly separate from Football, so
#    switching between the two topics produces a visibly different list.
#  - AI: sourced from TechCrunch, the one news_feeds.json entry seeded as
#    paywalled (see seed_news_feeds.py/news_feeds.json), so e2e/news-
#    paywall.spec.ts has a deterministic set of paywalled standalone
#    entries, and seed_news_groups.py's group (built from two of these AI
#    entries) comes out fully paywalled too.
SEED_NEWS_ENTRIES: dict[str, tuple[str, int]] = {
    # Sports
    "Football": ("ESPN Football News", 25),
    "Cricket": ("BBC Sport", 4),
    "Motorsport": ("Formula 1 - Latest News", 6),
    # Politics
    "Politics": ("New York Times - Politics", 6),
    # International Affairs
    "International Affairs": ("The Guardian - Middle East", 6),
    # Business
    "Markets And Finance": ("Wall Street Journal - Business", 6),
    # Technology
    "AI": ("TechCrunch", 8),
    # Science And Health
    "Health And Medicine": ("BBC News - World", 5),
    # Society
    "Media And Culture": ("Euronews - Culture", 5),
}

EXTERNAL_ID_PREFIX = "e2e-seed"


async def seed_news() -> None:
    async with SessionLocal() as db:
        sources = await list_news_feeds(db)
        sources_by_name = {source.name: source for source in sources}

        for tag_title, (source_name, count) in SEED_NEWS_ENTRIES.items():
            source = sources_by_name.get(source_name)
            if source is None:
                logger.warning(
                    "Skipping seed news for tag %s: unknown news feed %s "
                    "(has seed_news_feeds run?)",
                    tag_title,
                    source_name,
                )
                continue

            tag = await select_tag_by_title(tag_title, db)
            if tag is None:
                logger.warning(
                    "Skipping seed news for tag %s: tag not found (has seed_tags run?)",
                    tag_title,
                )
                continue

            slug = tag_title.lower().replace(" ", "-")
            news_items = [
                NewsItem(
                    title=f"{tag_title} update {n}",
                    link=f"https://example.com/e2e-seed/{slug}/{n}",
                    pub_date=datetime.now(UTC) - timedelta(hours=n),
                    external_id=f"{EXTERNAL_ID_PREFIX}:{slug}:{n}",
                )
                for n in range(1, count + 1)
            ]
            external_ids = [item.external_id for item in news_items]

            created = await insert_news_entries(news_items, source.id, db)
            logger.info(
                "Seeded %d new news entries for tag %s (%d already existed)",
                len(created),
                tag_title,
                len(news_items) - len(created),
            )

            entry_ids = await select_news_entry_ids_by_external_ids(external_ids, db)
            for entry_id in entry_ids:
                await set_news_entry_tag(entry_id, tag.id, db)
            logger.info(
                "Labelled %d news entries with tag %s", len(entry_ids), tag_title
            )


def main() -> None:
    asyncio.run(seed_news())


if __name__ == "__main__":
    main()
