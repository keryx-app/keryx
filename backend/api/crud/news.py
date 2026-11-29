"""Legacy: feed and story-update queries over news entries -- the ranked feed
query, items with given entities, and story-update existence. They read
`story_updates` and the score expression, so they move with stories and
ranking (KER-254, KER-256). News entry queries live in `api.domains.news`."""

import logging
import uuid
from collections.abc import Sequence

from sqlalchemy import Select, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from api.crud.news_scoring import build_news_score_expression
from infrastructure.models.news import (
    NewsEntryModel,
    StoryUpdate,
    Tag,
    news_entry_entities,
)

logger = logging.getLogger(__name__)


def _has_non_muted_tag(muted_tag_ids: list[str]):
    """SQLAlchemy predicate: the entry has at least one tag the user hasn't
    muted. An entry with no tags never matches -- consistent with the tag-id
    filter this replaced, which also excluded untagged entries."""
    if muted_tag_ids:
        return NewsEntryModel.tags.any(Tag.id.notin_(muted_tag_ids))
    return NewsEntryModel.tags.any()


async def story_exists(item_id: str, db: AsyncSession) -> bool:
    """Whether `item_id` is a story update id -- the id a feed or Top stories
    item carries. Used by `api.services.reader_events.record_story_expand`
    for its 404.
    """
    stmt = select(exists().where(StoryUpdate.id == item_id))
    result = await db.execute(stmt)
    return result.scalar_one()


def build_item_ids_with_entities_query(entity_ids: Sequence[str]) -> Select:
    """Story update ids of every update with an article linked to any of
    `entity_ids`, for the feed and Top stories. Articles not in an update
    yet are skipped, so the result never holds a NULL that would turn a
    `NOT IN` into no rows.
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
            item_key.notin_(build_item_ids_with_entities_query(muted_entity_ids))
        )
    stmt = stmt.group_by(item_key).order_by(rank)
    if limit is not None:
        stmt = stmt.limit(limit)
    return stmt
