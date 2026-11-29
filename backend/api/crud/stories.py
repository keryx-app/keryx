"""Legacy: the feed's story updates with their articles ordered by the reader's
personalized score. It reads the score expression (ranking), so it moves to
the ranking domain in KER-256. Everything else about stories lives in
`api.domains.stories`."""

import uuid
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.crud.news_scoring import build_news_score_expression
from api.domains.news.types import NewsEntryItem, NewsEntryTagItem
from api.domains.stories.types import StoryUpdateItem
from infrastructure.models.news import (
    NewsEntryModel,
    NewsFeed,
    StoryUpdate,
    Tag,
)


async def select_story_updates_by_ids(
    update_ids: list[str], user_id: uuid.UUID, db: AsyncSession
) -> list[StoryUpdateItem]:
    """The updates in `update_ids` with their tag and every article, each
    update's articles ordered by the reader's personalized score, best
    first. Unknown ids, and updates with no articles, are skipped. Returned
    in no particular order."""
    if not update_ids:
        return []

    updates = (
        (
            await db.execute(
                select(StoryUpdate)
                .options(selectinload(StoryUpdate.tag).selectinload(Tag.category))
                .where(StoryUpdate.id.in_(update_ids))
            )
        )
        .scalars()
        .all()
    )
    if not updates:
        return []

    score = build_news_score_expression(user_id)
    entries = await db.execute(
        select(NewsEntryModel)
        .options(
            selectinload(NewsEntryModel.news_feed).selectinload(NewsFeed.news_source),
            selectinload(NewsEntryModel.tags).selectinload(Tag.category),
        )
        .where(NewsEntryModel.story_update_id.in_([u.id for u in updates]))
        .order_by(NewsEntryModel.story_update_id, score.desc())
    )
    entries_by_update: dict[str, list[NewsEntryItem]] = defaultdict(list)
    for entry in entries.scalars().all():
        entries_by_update[entry.story_update_id].append(
            NewsEntryItem.model_validate(entry)
        )

    return [
        StoryUpdateItem(
            id=story_update.id,
            headline=story_update.headline,
            tag=NewsEntryTagItem.model_validate(story_update.tag),
            entries=entries_by_update[story_update.id],
        )
        for story_update in updates
        if entries_by_update.get(story_update.id)
    ]
