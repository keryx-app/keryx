"""Queries for `news_entries`: the ingestion upsert, lookups by id, the
classification status and extracted content, and the admin entry list."""

import logging
from datetime import datetime

from sqlalchemy import func, literal_column, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.domains.news.types import NewsEntryItem, NewsItem
from infrastructure.models.news import (
    ClassificationStatus,
    NewsEntryModel,
    NewsFeed,
    Tag,
)

logger = logging.getLogger(__name__)


async def insert_news_entries(
    news_items: list[NewsItem], feed_id: str, db: AsyncSession
) -> list[NewsItem]:
    """Upsert a batch of feed items, keyed on `url` (the article's <link>).

    A brand-new article is inserted. An article we already have (same
    `url`, e.g. a BBC re-publish with a bumped `#N` guid) has only its
    `title` and `summary` refreshed on the existing row (a re-publish
    without a summary keeps the old one). Its `date` is kept as first
    ingested: feeds without a <pubDate> (formula1.com) get "now" on every
    fetch, and feeds that bump <pubDate> on edits (BBC) would otherwise
    push old articles back to the top of the feed. The row's `id`,
    tags and entities are left untouched, and it is deliberately NOT
    re-classified.

    Input items are de-duplicated by `link` first (first occurrence
    wins), since `ON CONFLICT DO UPDATE` rejects a VALUES list that
    repeats the conflict target. Returns the items that were newly
    *inserted* (re-publishes excluded), for the caller to hand to the
    tagging pipeline.
    """
    if not news_items:
        return []

    items_by_url: dict[str, NewsItem] = {}
    for item in news_items:
        items_by_url.setdefault(item.link, item)
    deduped = list(items_by_url.values())

    insert_stmt = insert(NewsEntryModel).values(
        [
            {
                "title": item.title,
                "url": item.link,
                "date": item.pub_date,
                "external_id": item.external_id,
                "summary": item.summary,
                "news_feed_id": feed_id,
            }
            for item in deduped
        ]
    )
    stmt = insert_stmt.on_conflict_do_update(
        index_elements=["url"],
        set_={
            "title": insert_stmt.excluded.title,
            "summary": func.coalesce(
                insert_stmt.excluded.summary, NewsEntryModel.summary
            ),
        },
    ).returning(
        NewsEntryModel.url,
        literal_column("(xmax = 0)").label("inserted"),
    )

    result = await db.execute(stmt)
    await db.commit()

    inserted_urls = {row.url for row in result if row.inserted}
    created_items = [item for item in deduped if item.link in inserted_urls]
    logger.info(
        "Ingested %d feed items (%d new, %d re-published)",
        len(deduped),
        len(created_items),
        len(deduped) - len(created_items),
    )

    return created_items


async def update_missing_news_entry_summaries(
    summaries_by_url: dict[str, str], db: AsyncSession
) -> int:
    """Sets the summary of each article whose url is in `summaries_by_url`
    and that has none yet. Returns how many articles changed."""
    updated = 0
    for url, summary in summaries_by_url.items():
        result = await db.execute(
            update(NewsEntryModel)
            .where(NewsEntryModel.url == url, NewsEntryModel.summary.is_(None))
            .values(summary=summary)
        )
        updated += result.rowcount
    await db.commit()
    return updated


async def select_news_entries_by_ids(
    entry_ids: list[str], db: AsyncSession
) -> list[NewsEntryItem]:
    if not entry_ids:
        return []

    stmt = (
        select(NewsEntryModel)
        .options(
            selectinload(NewsEntryModel.news_feed).selectinload(NewsFeed.news_source),
            selectinload(NewsEntryModel.tags).selectinload(Tag.category),
        )
        .where(NewsEntryModel.id.in_(entry_ids))
    )
    result = await db.execute(stmt)
    return [NewsEntryItem.model_validate(row[0]) for row in result.fetchall()]


async def news_entry_exists(news_entry_id: str, db: AsyncSession) -> bool:
    """Whether a `news_entries` row with this id exists.

    Used by the bookmark and reader-event services to return a clean 404
    instead of letting a `news_entry_id` foreign key raise an
    IntegrityError on an unknown id.
    """
    stmt = (
        select(func.count())
        .select_from(NewsEntryModel)
        .where(NewsEntryModel.id == news_entry_id)
    )
    result = await db.execute(stmt)
    return result.scalar_one() > 0


async def select_news_entry_ids_by_external_ids(
    external_ids: list[str], db: AsyncSession
) -> list[str]:
    if not external_ids:
        return []

    stmt = select(NewsEntryModel.id).where(NewsEntryModel.external_id.in_(external_ids))
    result = await db.execute(stmt)
    return [row[0] for row in result.fetchall()]


async def set_news_entries_classification_status(
    entry_ids: list[str],
    status: ClassificationStatus,
    model: str,
    db: AsyncSession,
) -> None:
    """Sets `classification_status` and `classification_model` to the same
    values for every id in `entry_ids`, in one UPDATE. No-ops on an empty
    list, consistent with this module's other bulk-id functions (e.g.
    `select_news_entry_ids_by_external_ids`)."""
    if not entry_ids:
        return
    await db.execute(
        update(NewsEntryModel)
        .where(NewsEntryModel.id.in_(entry_ids))
        .values(classification_status=status, classification_model=model)
    )
    await db.commit()


async def set_news_entry_content(
    entry_id: str, content: str | None, db: AsyncSession
) -> None:
    """Sets `content` for a single entry. Called once per entry by
    `api.domains.news.service.extraction.extract_content_for_entry`, so each
    Inngest step commits only its own entry's outcome."""
    await db.execute(
        update(NewsEntryModel)
        .where(NewsEntryModel.id == entry_id)
        .values(content=content)
    )
    await db.commit()


async def count_news_entries_by_classification_status(
    status: ClassificationStatus,
    range_start: datetime,
    range_end: datetime,
    db: AsyncSession,
) -> int:
    """Count of entries with the given `classification_status`, dated within
    [range_start, range_end]. Used by tagging health's "uncategorized" stat
    (see `service.tagging_health.get_tagging_health`), which reports how
    many entries the LLM classifier left `UNCATEGORIZED` in the requested
    range."""
    stmt = (
        select(func.count())
        .select_from(NewsEntryModel)
        .where(
            NewsEntryModel.classification_status == status,
            NewsEntryModel.date >= range_start,
            NewsEntryModel.date <= range_end,
        )
    )
    result = await db.execute(stmt)
    return result.scalar_one()


def _apply_news_entry_filters(
    stmt, tag_id: str | None, feed_id: str | None, uncategorized_only: bool
):
    """Shared WHERE-clause builder for the two functions below, so the
    filter semantics used for the paginated `items` query and its matching
    `total` count can never drift apart."""
    if tag_id is not None:
        stmt = stmt.where(NewsEntryModel.tags.any(Tag.id == tag_id))
    if feed_id is not None:
        stmt = stmt.where(NewsEntryModel.news_feed_id == feed_id)
    if uncategorized_only:
        stmt = stmt.where(
            NewsEntryModel.classification_status == ClassificationStatus.UNCATEGORIZED
        )
    return stmt


async def count_news_entries_filtered(
    tag_id: str | None,
    feed_id: str | None,
    uncategorized_only: bool,
    db: AsyncSession,
) -> int:
    stmt = select(func.count()).select_from(NewsEntryModel)
    stmt = _apply_news_entry_filters(stmt, tag_id, feed_id, uncategorized_only)
    result = await db.execute(stmt)
    return result.scalar_one()


async def select_news_entries_filtered(
    tag_id: str | None,
    feed_id: str | None,
    uncategorized_only: bool,
    limit: int,
    offset: int,
    db: AsyncSession,
) -> list[NewsEntryItem]:
    stmt = (
        select(NewsEntryModel)
        .options(
            selectinload(NewsEntryModel.news_feed).selectinload(NewsFeed.news_source),
            selectinload(NewsEntryModel.tags).selectinload(Tag.category),
        )
        .order_by(NewsEntryModel.date.desc())
        .limit(limit)
        .offset(offset)
    )
    stmt = _apply_news_entry_filters(stmt, tag_id, feed_id, uncategorized_only)
    result = await db.execute(stmt)
    return [NewsEntryItem.model_validate(row[0]) for row in result.fetchall()]


async def count_entries_published_since(
    since: datetime, until: datetime, db: AsyncSession
) -> int:
    """How many articles have a published `date` at or after `since` and
    before `until`."""
    stmt = (
        select(func.count())
        .select_from(NewsEntryModel)
        .where(NewsEntryModel.date >= since, NewsEntryModel.date < until)
    )
    return (await db.execute(stmt)).scalar_one()
