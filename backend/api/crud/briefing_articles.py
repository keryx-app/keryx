"""Live data for the stories in a briefing (KER-177): their articles, with
publisher, paywall, update headline and tag, and their subject regions.
`api.services.briefing_view` turns these into what the reader sees.

A story is keyed by its story update (KER-219), the same key
`story_candidates` uses.
"""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import (
    NewsEntryModel,
    NewsFeed,
    NewsSource,
    Region,
    RegionRole,
    StoryUpdate,
    Tag,
    news_entry_regions,
)


class StoryArticleRow(BaseModel):
    entry_id: str
    item_id: str
    title: str
    url: str
    date: datetime
    source_id: str
    source_name: str
    is_paywalled: bool
    headline: str | None
    tag_id: str
    tag_title: str


class RegionChipRow(BaseModel):
    id: str
    name: str


async def select_story_articles(
    item_ids: list[str], db: AsyncSession
) -> list[StoryArticleRow]:
    """Every article of the story updates in `item_ids`, with the update's
    headline (NULL for a single article, whose own title stands in) and tag.
    One row per article."""
    if not item_ids:
        return []
    stmt = (
        select(
            NewsEntryModel.id,
            NewsEntryModel.story_update_id,
            NewsEntryModel.title,
            NewsEntryModel.url,
            NewsEntryModel.date,
            NewsSource.id,
            NewsSource.name,
            NewsSource.is_paywalled,
            StoryUpdate.headline,
            Tag.id,
            Tag.title,
        )
        .select_from(NewsEntryModel)
        .join(StoryUpdate, StoryUpdate.id == NewsEntryModel.story_update_id)
        .join(Tag, Tag.id == StoryUpdate.tag_id)
        .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
        .join(NewsSource, NewsSource.id == NewsFeed.news_source_id)
        .where(NewsEntryModel.story_update_id.in_(item_ids))
    )
    result = await db.execute(stmt)
    return [
        StoryArticleRow(
            entry_id=entry_id,
            item_id=item_id,
            title=title,
            url=url,
            date=date,
            source_id=source_id,
            source_name=source_name,
            is_paywalled=is_paywalled,
            headline=headline,
            tag_id=tag,
            tag_title=tag_title,
        )
        for (
            entry_id,
            item_id,
            title,
            url,
            date,
            source_id,
            source_name,
            is_paywalled,
            headline,
            tag,
            tag_title,
        ) in result.all()
    ]


async def select_subject_regions(
    entry_ids: list[str], db: AsyncSession
) -> dict[str, list[RegionChipRow]]:
    """For each article in `entry_ids` that has any, the regions it is
    about (role `subject`), by name."""
    if not entry_ids:
        return {}
    result = await db.execute(
        select(news_entry_regions.c.news_entry_id, Region.id, Region.name)
        .join(Region, Region.id == news_entry_regions.c.region_id)
        .where(
            news_entry_regions.c.news_entry_id.in_(entry_ids),
            news_entry_regions.c.role == RegionRole.SUBJECT,
        )
        .order_by(Region.name)
    )
    regions: dict[str, list[RegionChipRow]] = {}
    for entry_id, region_id, name in result.all():
        regions.setdefault(entry_id, []).append(RegionChipRow(id=region_id, name=name))
    return regions
