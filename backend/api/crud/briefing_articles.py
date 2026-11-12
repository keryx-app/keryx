"""Live data for the stories in a briefing (KER-177): their articles, with
publisher, paywall, group title and tag, and their subject regions.
`api.services.briefing_view` turns these into what the reader sees.

A story is keyed like a feed item: the `NewsGroup.id` for a grouped entry,
the entry's own id for a standalone one. Only tagged entries count, the
same rule `story_candidates` uses.
"""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import exists, func, null, select, union_all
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
    # Two branches, each starting from an id lookup (group id on
    # news_group_entries, entry id on news_entries) so neither scans history.
    grouped = (
        select(
            NewsEntryModel.id.label("entry_id"),
            news_group_entries.c.news_group_id.label("item_id"),
            NewsEntryModel.title.label("title"),
            NewsEntryModel.url.label("url"),
            NewsEntryModel.date.label("date"),
            NewsSource.id.label("source_id"),
            NewsSource.name.label("source_name"),
            NewsSource.is_paywalled.label("is_paywalled"),
            NewsGroup.title.label("group_title"),
            Tag.id.label("tag_id"),
            Tag.title.label("tag_title"),
        )
        .select_from(news_group_entries)
        .join(NewsGroup, NewsGroup.id == news_group_entries.c.news_group_id)
        .join(NewsEntryModel, NewsEntryModel.id == news_group_entries.c.news_entry_id)
        .join(Tag, Tag.id == NewsGroup.tag_id)
        .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
        .join(NewsSource, NewsSource.id == NewsFeed.news_source_id)
        .where(
            news_group_entries.c.news_group_id.in_(item_ids),
            exists().where(news_entry_tags.c.news_entry_id == NewsEntryModel.id),
        )
    )
    # An entry with several tag rows appears once, under its lowest tag id.
    lowest_tag_id = (
        select(func.min(news_entry_tags.c.tag_id))
        .where(news_entry_tags.c.news_entry_id == NewsEntryModel.id)
        .correlate(NewsEntryModel)
        .scalar_subquery()
    )
    standalone = (
        select(
            NewsEntryModel.id.label("entry_id"),
            NewsEntryModel.id.label("item_id"),
            NewsEntryModel.title.label("title"),
            NewsEntryModel.url.label("url"),
            NewsEntryModel.date.label("date"),
            NewsSource.id.label("source_id"),
            NewsSource.name.label("source_name"),
            NewsSource.is_paywalled.label("is_paywalled"),
            null().label("group_title"),
            Tag.id.label("tag_id"),
            Tag.title.label("tag_title"),
        )
        .select_from(NewsEntryModel)
        .join(Tag, Tag.id == lowest_tag_id)
        .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
        .join(NewsSource, NewsSource.id == NewsFeed.news_source_id)
        .where(
            NewsEntryModel.id.in_(item_ids),
            ~exists().where(news_group_entries.c.news_entry_id == NewsEntryModel.id),
        )
    )
    stmt = union_all(grouped, standalone)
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
