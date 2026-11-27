import logging
import uuid
from collections.abc import Sequence
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import Select, case, exists, func, literal_column, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from api.crud.entities import EntryEntityItem
from api.crud.news_scoring import build_news_score_expression
from api.crud.tags import TagCategoryItem
from infrastructure.models.news import (
    ClassificationStatus,
    FeedType,
    NewsEntryModel,
    NewsFeed,
    NewsGroup,
    NewsSource,
    Tag,
    news_entry_entities,
    news_group_entries,
)

logger = logging.getLogger(__name__)


class NewsItem(BaseModel):
    title: str
    link: str
    pub_date: datetime
    external_id: str


class NewsFeedItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str
    feed_url: str
    feed_type: FeedType


class NewsSourceItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str
    is_paywalled: bool


class NewsFeedStatsItem(BaseModel):
    total_ingested: int
    ingested_last_24h: int


class NewsFeedWithStatsItem(NewsFeedItem):
    stats: NewsFeedStatsItem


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
    news_feed: NewsFeedItem
    # Whether this entry's feed belongs to a paywalled source. Defaults to
    # False for the same reason `classification_status` below does --
    # `tests/unit/api/services/test_tagging.py` and
    # `tests/unit/api/services/test_summaries.py` construct `NewsEntryItem`
    # directly without it. Every real construction path goes through
    # `.model_validate()` against the ORM object, whose `is_paywalled`
    # property requires `news_feed`/`news_feed.news_source` to be
    # eager-loaded (see `NewsEntryModel.is_paywalled`), so the default
    # never masks a real value there.
    is_paywalled: bool = False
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
    # Whether the requesting user has bookmarked this entry
    bookmarked: bool = False
    # Extracted article body text (api.services.content_extraction),
    content: str | None = None
    # The entry's entities with the requesting reader's rule for each, set
    # by `api.services.news.attach_entities_to_entries`. Deliberately NOT
    # called `entities`: `NewsEntryModel.entities` is a lazy ORM
    # relationship, and `model_validate(orm_obj)` would read it under that
    # name, triggering a lazy load that fails in an async session.
    # `NewsEntryOut.entities` (api/routers/news/schemas.py) reads this field.
    entities_with_rules: list[EntryEntityItem] = []


async def insert_news_entries(
    news_items: list[NewsItem], feed_id: str, db: AsyncSession
) -> list[NewsItem]:
    """Upsert a batch of feed items, keyed on `url` (the article's <link>).

    A brand-new article is inserted. An article we already have (same
    `url`, e.g. a BBC re-publish with a bumped `#N` guid) has only its
    `title` refreshed on the existing row. Its `date` is kept as first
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
                "news_feed_id": feed_id,
            }
            for item in deduped
        ]
    )
    stmt = insert_stmt.on_conflict_do_update(
        index_elements=["url"],
        set_={"title": insert_stmt.excluded.title},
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


async def select_news_feeds(db: AsyncSession) -> list[NewsFeedItem]:
    q = select(NewsFeed)
    result = await db.execute(q)
    return [NewsFeedItem.model_validate(row[0]) for row in result.fetchall()]


async def insert_news_feed(
    name: str, feed_url: str, feed_type: FeedType, news_source_id: str, db: AsyncSession
) -> NewsFeedItem:
    stmt = (
        insert(NewsFeed)
        .values(
            name=name,
            feed_url=feed_url,
            feed_type=feed_type,
            news_source_id=news_source_id,
        )
        .returning(NewsFeed)
    )
    result = await db.execute(stmt)
    await db.commit()
    created_feed = result.fetchone()[0]
    return NewsFeedItem.model_validate(created_feed)


async def select_news_source_by_name(
    name: str, db: AsyncSession
) -> NewsSourceItem | None:
    q = select(NewsSource).where(NewsSource.name == name)
    result = await db.execute(q)
    row = result.fetchone()
    return NewsSourceItem.model_validate(row[0]) if row else None


async def insert_news_source(
    name: str, is_paywalled: bool, db: AsyncSession
) -> NewsSourceItem:
    stmt = (
        insert(NewsSource)
        .values(name=name, is_paywalled=is_paywalled)
        .returning(NewsSource)
    )
    result = await db.execute(stmt)
    await db.commit()
    created_source = result.fetchone()[0]
    return NewsSourceItem.model_validate(created_source)


async def update_news_source_is_paywalled(
    news_source_id: str, is_paywalled: bool, db: AsyncSession
) -> NewsSourceItem:
    stmt = (
        update(NewsSource)
        .where(NewsSource.id == news_source_id)
        .values(is_paywalled=is_paywalled)
        .returning(NewsSource)
    )
    result = await db.execute(stmt)
    await db.commit()
    updated_source = result.fetchone()[0]
    return NewsSourceItem.model_validate(updated_source)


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


async def story_exists(item_id: str, db: AsyncSession) -> bool:
    """Whether `item_id` exists as a `news_groups` id or a `news_entries` id.
    A standalone entry is its own story, but an id of an entry inside a group
    also passes, so callers should send the group id for grouped stories.
    Used by `api.services.reader_events.record_story_expand` for its 404.
    """
    stmt = select(
        or_(
            exists().where(NewsGroup.id == item_id),
            exists().where(NewsEntryModel.id == item_id),
        )
    )
    result = await db.execute(stmt)
    return result.scalar_one()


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


async def select_news_feed_stats(
    cutoff: datetime, db: AsyncSession
) -> dict[str, NewsFeedStatsItem]:
    """Per-feed total and last-24h ingestion counts, keyed by feed id.

    Left-joins from NewsFeed so every feed appears even with zero
    entries -- func.count(NewsEntryModel.id) skips the resulting NULL row
    in that case, giving 0 rather than 1.
    """
    recent_case = case((NewsEntryModel.ingested_at >= cutoff, 1))
    stmt = (
        select(
            NewsFeed.id,
            func.count(NewsEntryModel.id),
            func.count(recent_case),
        )
        .outerjoin(NewsEntryModel, NewsEntryModel.news_feed_id == NewsFeed.id)
        .group_by(NewsFeed.id)
    )
    result = await db.execute(stmt)
    return {
        feed_id: NewsFeedStatsItem(total_ingested=total, ingested_last_24h=recent)
        for feed_id, total, recent in result.all()
    }


def build_item_ids_with_entities_query(entity_ids: Sequence[str]) -> Select:
    """Item keys (the `NewsGroup.id` of a grouped entry, the entry's own id
    otherwise) of every story with an article linked to any of
    `entity_ids`. Meant for `.in_(...)` / `.notin_(...)`. Uses its own
    aliases so it never auto-correlates to an outer query's
    `news_group_entries`."""
    links = news_entry_entities.alias("muted_entity_links")
    groups = news_group_entries.alias("muted_entity_groups")
    return (
        select(func.coalesce(groups.c.news_group_id, links.c.news_entry_id))
        .select_from(links)
        .outerjoin(groups, groups.c.news_entry_id == links.c.news_entry_id)
        .where(links.c.entity_id.in_(entity_ids))
    )


def _update_ids_with_entities_query(entity_ids: Sequence[str]) -> Select:
    """Story update ids of every update with an article linked to any of
    `entity_ids`, for the feed. Articles not in an update yet are skipped, so
    the result never holds a NULL that would turn a `NOT IN` into no rows.
    Uses its own aliases so it never auto-correlates to the outer feed
    query's `news_entries`."""
    links = news_entry_entities.alias("muted_entity_links")
    entries = aliased(NewsEntryModel, name="muted_entity_entries")
    return (
        select(entries.story_update_id)
        .select_from(links)
        .join(entries, entries.id == links.c.news_entry_id)
        .where(
            links.c.entity_id.in_(entity_ids),
            entries.story_update_id.is_not(None),
        )
    )


def build_ranked_feed_query(
    muted_tag_ids: list[str],
    user_id: uuid.UUID,
    muted_entity_ids: Sequence[str] = (),
    limit: int | None = None,
) -> Select:
    """The reader's ranked feed as `(item_key, rank)` rows, best first. An
    `item_key` is a `StoryUpdate.id`; articles not in an update yet are left
    out until grouping gives them one. `rank` starts at 0 and follows the
    average entry score from `build_news_score_expression`, then the latest
    entry date. Updates with an article carrying any of `muted_entity_ids`
    are left out. `limit` keeps only the top items.
    `api.crud.user_feed.rebuild_user_feed_cache` inserts these rows straight
    into `user_feed_items` (KER-211), so the ids never leave Postgres.
    """
    score = build_news_score_expression(user_id)
    item_key = NewsEntryModel.story_update_id
    rank = (
        func.row_number().over(
            order_by=(func.avg(score).desc(), func.max(NewsEntryModel.date).desc())
        )
        - 1
    ).label("rank")
    stmt = (
        select(item_key.label("item_key"), rank)
        .select_from(NewsEntryModel)
        .where(item_key.is_not(None), _has_non_muted_tag(muted_tag_ids))
    )
    if muted_entity_ids:
        stmt = stmt.where(
            item_key.notin_(_update_ids_with_entities_query(muted_entity_ids))
        )
    stmt = stmt.group_by(item_key).order_by(rank)
    if limit is not None:
        stmt = stmt.limit(limit)
    return stmt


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
