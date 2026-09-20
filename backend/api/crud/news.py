import logging
import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import case, func, literal_column, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.crud.news_scoring import build_news_score_expression
from api.crud.tags import TagCategoryItem
from infrastructure.models.news import (
    ClassificationStatus,
    FeedType,
    NewsEntryModel,
    NewsSource,
    Tag,
    news_group_entries,
)
from infrastructure.models.user import VoteType

logger = logging.getLogger(__name__)


class NewsItem(BaseModel):
    title: str
    link: str
    pub_date: datetime
    external_id: str


class NewsSourceItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str
    feed_url: str
    feed_type: FeedType


class NewsSourceStatsItem(BaseModel):
    total_ingested: int
    ingested_last_24h: int


class NewsSourceWithStatsItem(NewsSourceItem):
    stats: NewsSourceStatsItem


class NewsEntryTagItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    title: str
    category: TagCategoryItem


class NewsEntryItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    title: str
    url: str
    date: datetime
    external_id: str | None
    news_source: NewsSourceItem
    tag: NewsEntryTagItem | None = None
    # Defaults to PENDING (matching the column's own DB default) rather
    # than being required, since `tests/unit/api/services/test_tagging.py`
    # constructs `NewsEntryItem` directly without it (see that file's
    # `make_entry` helper) -- a required field would break that existing
    # test. Every real construction path (`select_news_entries_by_ids` and
    # `select_news_entries_filtered` below) goes through `.model_validate()`
    # against the ORM object, which always has this column populated, so
    # the default never actually masks a real value here -- it only keeps
    # pre-existing hand-built test fixtures working.
    classification_status: ClassificationStatus = ClassificationStatus.PENDING
    # The requesting user's vote on this entry, populated by
    # `api.services.news.list_news_for_user`. `None` = not voted. Left off
    # the crud select functions on purpose -- votes are per-user, so the
    # service layer joins them in rather than every news query carrying a
    # user_id.
    vote: VoteType | None = None
    # Whether the requesting user has bookmarked this entry
    bookmarked: bool = False
    # Extracted article body text (api.services.content_extraction),
    content: str | None = None


async def insert_news_entries(
    news_items: list[NewsItem], source_id: str, db: AsyncSession
) -> list[NewsItem]:
    """Upsert a batch of feed items, keyed on `url` (the article's <link>).

    A brand-new article is inserted. An article we already have (same
    `url`, e.g. a BBC re-publish with a bumped `#N` guid) has its `title`
    and `date` refreshed on the existing row -- the row's `id`, votes,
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
                "news_source_id": source_id,
            }
            for item in deduped
        ]
    )
    stmt = insert_stmt.on_conflict_do_update(
        index_elements=["url"],
        set_={
            "title": insert_stmt.excluded.title,
            "date": insert_stmt.excluded.date,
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


async def select_news_sources(db: AsyncSession) -> list[NewsSourceItem]:
    q = select(NewsSource)
    result = await db.execute(q)
    return [NewsSourceItem.model_validate(row[0]) for row in result.fetchall()]


async def insert_news_source(
    name: str, feed_url: str, feed_type: FeedType, db: AsyncSession
) -> NewsSourceItem:
    stmt = (
        insert(NewsSource)
        .values(name=name, feed_url=feed_url, feed_type=feed_type)
        .returning(NewsSource)
    )
    result = await db.execute(stmt)
    await db.commit()
    created_source = result.fetchone()[0]
    return NewsSourceItem.model_validate(created_source)


def _has_non_muted_tag(muted_tag_ids: list[str]):
    """SQLAlchemy predicate: the entry has at least one tag the user hasn't
    muted. An entry with no tags never matches -- consistent with the tag-id
    filter this replaced, which also excluded untagged entries."""
    if muted_tag_ids:
        return NewsEntryModel.tags.any(Tag.id.notin_(muted_tag_ids))
    return NewsEntryModel.tags.any()


async def select_news_entries_by_ids(
    entry_ids: list[str], db: AsyncSession
) -> list[NewsEntryItem]:
    if not entry_ids:
        return []

    stmt = (
        select(NewsEntryModel)
        .options(
            selectinload(NewsEntryModel.news_source),
            selectinload(NewsEntryModel.tags).selectinload(Tag.category),
        )
        .where(NewsEntryModel.id.in_(entry_ids))
    )
    result = await db.execute(stmt)
    return [NewsEntryItem.model_validate(row[0]) for row in result.fetchall()]


async def news_entry_exists(news_entry_id: str, db: AsyncSession) -> bool:
    """Whether a `news_entries` row with this id exists.

    Used by `api.services.votes.cast_vote` to return a clean 404 instead of
    letting the `votes.news_entry_id` foreign key raise an IntegrityError on
    an unknown id.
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
    `api.services.content_extraction.extract_content_for_entry`, so each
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
    (see api.services.tags.get_tagging_health), which reports how many
    entries the LLM classifier left `UNCATEGORIZED` in the requested range."""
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
    stmt, tag_id: str | None, source_id: str | None, uncategorized_only: bool
):
    """Shared WHERE-clause builder for the two functions below, so the
    filter semantics used for the paginated `items` query and its matching
    `total` count can never drift apart."""
    if tag_id is not None:
        stmt = stmt.where(NewsEntryModel.tags.any(Tag.id == tag_id))
    if source_id is not None:
        stmt = stmt.where(NewsEntryModel.news_source_id == source_id)
    if uncategorized_only:
        stmt = stmt.where(
            NewsEntryModel.classification_status == ClassificationStatus.UNCATEGORIZED
        )
    return stmt


async def count_news_entries_filtered(
    tag_id: str | None,
    source_id: str | None,
    uncategorized_only: bool,
    db: AsyncSession,
) -> int:
    stmt = select(func.count()).select_from(NewsEntryModel)
    stmt = _apply_news_entry_filters(stmt, tag_id, source_id, uncategorized_only)
    result = await db.execute(stmt)
    return result.scalar_one()


async def select_news_entries_filtered(
    tag_id: str | None,
    source_id: str | None,
    uncategorized_only: bool,
    limit: int,
    offset: int,
    db: AsyncSession,
) -> list[NewsEntryItem]:
    stmt = (
        select(NewsEntryModel)
        .options(
            selectinload(NewsEntryModel.news_source),
            selectinload(NewsEntryModel.tags).selectinload(Tag.category),
        )
        .order_by(NewsEntryModel.date.desc())
        .limit(limit)
        .offset(offset)
    )
    stmt = _apply_news_entry_filters(stmt, tag_id, source_id, uncategorized_only)
    result = await db.execute(stmt)
    return [NewsEntryItem.model_validate(row[0]) for row in result.fetchall()]


async def select_news_source_stats(
    cutoff: datetime, db: AsyncSession
) -> dict[str, NewsSourceStatsItem]:
    """Per-source total and last-24h ingestion counts, keyed by source id.

    Left-joins from NewsSource so every source appears even with zero
    entries -- func.count(NewsEntryModel.id) skips the resulting NULL row
    in that case, giving 0 rather than 1.
    """
    recent_case = case((NewsEntryModel.ingested_at >= cutoff, 1))
    stmt = (
        select(
            NewsSource.id,
            func.count(NewsEntryModel.id),
            func.count(recent_case),
        )
        .outerjoin(NewsEntryModel, NewsEntryModel.news_source_id == NewsSource.id)
        .group_by(NewsSource.id)
    )
    result = await db.execute(stmt)
    return {
        source_id: NewsSourceStatsItem(total_ingested=total, ingested_last_24h=recent)
        for source_id, total, recent in result.all()
    }


async def count_news_feed_items(muted_tag_ids: list[str], db: AsyncSession) -> int:
    """Count of feed items -- a `NewsGroup` counts as one item regardless of
    how many entries it has -- matching the non-muted-tag filter used
    everywhere else in this module."""
    item_key = func.coalesce(news_group_entries.c.news_group_id, NewsEntryModel.id)
    inner = (
        select(item_key.label("item_key"))
        .select_from(NewsEntryModel)
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .where(_has_non_muted_tag(muted_tag_ids))
        .group_by(item_key)
    ).subquery()
    result = await db.execute(select(func.count()).select_from(inner))
    return result.scalar_one()


async def select_news_feed_item_ids(
    muted_tag_ids: list[str],
    user_id: uuid.UUID,
    limit: int,
    offset: int,
    db: AsyncSession,
) -> list[str]:
    """An ordered page of feed-item keys -- a `NewsGroup.id` for a grouped
    item, a `NewsEntryModel.id` for a standalone one -- ranked by the
    average of each item's members' personalized scores (a standalone
    entry's "average" is just its own score), with each item's most recent
    member's `date` as a tie-breaker -- mirrors the old per-entry `score
    DESC, date DESC` ordering this superseded, needed because articles old
    enough to hit the recency term's decay-exponent clamp (see
    news_scoring.py) all tie on score otherwise. The caller (`api.services.
    news.list_news_for_user`) resolves each key into full data via
    `select_news_groups_by_ids` / `select_news_entries_by_ids`.
    """
    score = build_news_score_expression(user_id)
    item_key = func.coalesce(news_group_entries.c.news_group_id, NewsEntryModel.id)
    stmt = (
        select(item_key.label("item_key"))
        .select_from(NewsEntryModel)
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .where(_has_non_muted_tag(muted_tag_ids))
        .group_by(item_key)
        .order_by(func.avg(score).desc(), func.max(NewsEntryModel.date).desc())
        .limit(limit)
        .offset(offset)
    )
    result = await db.execute(stmt)
    return [row.item_key for row in result.all()]


async def select_all_news_feed_item_ids(
    muted_tag_ids: list[str], user_id: uuid.UUID, db: AsyncSession
) -> list[str]:
    """Every feed-item key -- a `NewsGroup.id` for a grouped item, a
    `NewsEntryModel.id` for a standalone one -- ranked the same way as
    `select_news_feed_item_ids` above, but unbounded (no limit/offset).
    Used by `api.services.news.refresh_feed_cache_for_user` to compute a
    user's complete ranked feed for the `user_feed_items` cache table,
    which `GET /news` then reads a page of.
    """
    score = build_news_score_expression(user_id)
    item_key = func.coalesce(news_group_entries.c.news_group_id, NewsEntryModel.id)
    stmt = (
        select(item_key.label("item_key"))
        .select_from(NewsEntryModel)
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .where(_has_non_muted_tag(muted_tag_ids))
        .group_by(item_key)
        .order_by(func.avg(score).desc(), func.max(NewsEntryModel.date).desc())
    )
    result = await db.execute(stmt)
    return [row.item_key for row in result.all()]
