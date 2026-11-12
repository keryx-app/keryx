"""Live data for the stories in a briefing (KER-177): their articles, with
publisher, paywall, group title and tag, and their subject regions.
`api.services.briefing_view` turns these into what the reader sees.

A story is keyed like a feed item: the `NewsGroup.id` for a grouped entry,
the entry's own id for a standalone one. Only tagged entries count, the
same rule `story_candidates` uses.
"""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import (
    NewsEntryModel,
    NewsFeed,
    NewsGroup,
    NewsSource,
    Region,
    RegionRole,
    Tag,
    news_entry_regions,
    news_entry_tags,
    news_group_entries,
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
    group_title: str | None
    tag_id: str
    tag_title: str


class RegionChipRow(BaseModel):
    id: str
    name: str


async def select_story_articles(
    item_ids: list[str], db: AsyncSession
) -> list[StoryArticleRow]:
    """Every tagged article of the stories in `item_ids`. A grouped
    article's tag is its group's tag. One row per article."""
    if not item_ids:
        return []
    item_key = func.coalesce(news_group_entries.c.news_group_id, NewsEntryModel.id)
    tag_id = func.coalesce(NewsGroup.tag_id, news_entry_tags.c.tag_id)
    stmt = (
        select(
            NewsEntryModel.id,
            item_key,
            NewsEntryModel.title,
            NewsEntryModel.url,
            NewsEntryModel.date,
            NewsSource.id,
            NewsSource.name,
            NewsSource.is_paywalled,
            NewsGroup.title,
            Tag.id,
            Tag.title,
        )
        .select_from(NewsEntryModel)
        .join(news_entry_tags, news_entry_tags.c.news_entry_id == NewsEntryModel.id)
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .outerjoin(NewsGroup, NewsGroup.id == news_group_entries.c.news_group_id)
        .join(Tag, Tag.id == tag_id)
        .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
        .join(NewsSource, NewsSource.id == NewsFeed.news_source_id)
        .where(
            or_(
                news_group_entries.c.news_group_id.in_(item_ids),
                and_(
                    news_group_entries.c.news_group_id.is_(None),
                    NewsEntryModel.id.in_(item_ids),
                ),
            )
        )
        # DISTINCT ON: an article with several tag rows still appears once.
        .distinct(NewsEntryModel.id)
        .order_by(NewsEntryModel.id, Tag.id)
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
            group_title=group_title,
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
            group_title,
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
