"""What the reader sees of a story's articles: chips, publishers and the
representative article. Pure functions, no I/O.

- tags: one chip per distinct tag, the representative's first, then by title.
- regions: `subject` regions across the story's articles, most articles
  first, then by name, at most MAX_REGION_CHIPS.
- publishers: up to MAX_PUBLISHER_NAMES distinct names, newest article
  first. `publisher_count` counts every distinct publisher.
- representative article: the newest non-paywalled article of the
  representative update (`item_id == candidate_id`), or its newest article
  if they are all paywalled.
"""

from collections import Counter
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.articles import (
    select_story_articles,
    select_subject_regions,
)
from api.domains.stories.crud.views import (
    select_story_overviews,
    select_story_update_ids_of_entries,
    story_update_exists,
)
from api.domains.stories.types import RegionChipRow, StoryArticleRow, StoryOverviewItem

MAX_PUBLISHER_NAMES = 3
MAX_REGION_CHIPS = 3


class TagChip(BaseModel):
    id: str
    title: str


class RegionChip(BaseModel):
    id: str
    name: str


class MatchedView(BaseModel):
    tags: list[str]
    regions: list[str]
    entities: list[str]


class ArticleView(BaseModel):
    entry_id: str
    title: str
    url: str
    date: datetime
    publisher: str
    is_paywalled: bool


def representative_article(
    candidate_id: str, articles: list[StoryArticleRow]
) -> StoryArticleRow:
    story = [a for a in articles if a.item_id == candidate_id] or articles
    free = [a for a in story if not a.is_paywalled]
    return (free or story)[0]


def tag_chips(rep: StoryArticleRow, articles: list[StoryArticleRow]) -> list[TagChip]:
    others = {
        a.tag_id: TagChip(id=a.tag_id, title=a.tag_title)
        for a in articles
        if a.tag_id != rep.tag_id
    }
    return [
        TagChip(id=rep.tag_id, title=rep.tag_title),
        *sorted(others.values(), key=lambda tag: tag.title),
    ]


def region_chips(
    articles: list[StoryArticleRow], subject_regions: dict[str, list[RegionChipRow]]
) -> list[RegionChip]:
    counts: Counter[str] = Counter()
    names: dict[str, str] = {}
    for a in articles:
        for region in subject_regions.get(a.entry_id, []):
            counts[region.id] += 1
            names[region.id] = region.name
    ranked = sorted(
        counts, key=lambda region_id: (-counts[region_id], names[region_id])
    )
    return [
        RegionChip(id=region_id, name=names[region_id])
        for region_id in ranked[:MAX_REGION_CHIPS]
    ]


def publisher_names(articles: list[StoryArticleRow]) -> tuple[list[str], int]:
    names: dict[str, str] = {}
    for a in articles:
        names.setdefault(a.source_id, a.source_name)
    return list(names.values())[:MAX_PUBLISHER_NAMES], len(names)


async def update_exists(update_id: str, db: AsyncSession) -> bool:
    """Whether `update_id` is a story update id (the id feed and Top stories
    items carry)."""
    return await story_update_exists(update_id, db)


async def story_overviews(
    update_ids: list[str], db: AsyncSession
) -> dict[str, StoryOverviewItem]:
    """Each update's story overview (its story's updates, oldest first), keyed
    by update id."""
    return await select_story_overviews(update_ids, db)


async def update_ids_of_entries(
    entry_ids: list[str], db: AsyncSession
) -> dict[str, str]:
    """{entry id: story update id} for the entries that are in an update."""
    return await select_story_update_ids_of_entries(entry_ids, db)


async def story_articles(
    item_ids: list[str], db: AsyncSession
) -> list[StoryArticleRow]:
    """Every article of these story updates."""
    return await select_story_articles(item_ids, db)


async def subject_regions(
    entry_ids: list[str], db: AsyncSession
) -> dict[str, list[RegionChipRow]]:
    """Each entry's `subject` regions."""
    return await select_subject_regions(entry_ids, db)
