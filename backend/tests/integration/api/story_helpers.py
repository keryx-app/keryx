"""Test-data helpers shared by the story integration tests."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import insert

from api.crud.story_candidates import StoryCandidateRow
from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_entities import link_entities_to_news_entry
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.stories.crud.updates import (
    insert_story_update,
    upsert_standalone_story_update,
)
from api.domains.taxonomy.crud.entities import get_or_create_entities
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import (
    FeedType,
    Region,
    RegionKind,
    RegionRole,
    news_entry_regions,
)


class StoryWorld:
    """Builds tags, sources, entries, regions and entities for one test."""

    def __init__(self, db):
        self.db = db
        self._counter = 0
        self._category_id: str | None = None
        self._feeds: dict[str, str] = {}

    def _next(self) -> int:
        self._counter += 1
        return self._counter

    async def tag(self, title: str) -> str:
        if self._category_id is None:
            category = await insert_tag_category("Story Category", self.db)
            self._category_id = category.id
        return (await insert_tag(title, self._category_id, self.db)).id

    async def entry(
        self,
        tag_id: str,
        *,
        source: str = "Source A",
        hours_old: float = 1.0,
        title: str = "A headline",
        paywalled: bool = False,
    ) -> str:
        if source not in self._feeds:
            news_source = await insert_news_source(source, paywalled, self.db)
            feed = await insert_news_feed(
                source,
                f"https://example.com/{source}.xml",
                FeedType.RSS,
                news_source.id,
                self.db,
            )
            self._feeds[source] = feed.id
        external_id = f"story-ext-{self._next()}"
        item = NewsItem(
            title=title,
            link=f"https://example.com/{external_id}",
            pub_date=datetime.now(UTC) - timedelta(hours=hours_old),
            external_id=external_id,
        )
        await insert_news_entries([item], self._feeds[source], self.db)
        [entry_id] = await select_news_entry_ids_by_external_ids([external_id], self.db)
        await set_news_entry_tag(entry_id, tag_id, self.db)
        # Grouping gives every tagged entry a story update of its own.
        await upsert_standalone_story_update(entry_id, tag_id, self.db)
        return entry_id

    async def group(self, title: str, tag_id: str, entry_ids: list[str]) -> str:
        return await insert_story_update(title, tag_id, entry_ids, self.db)

    async def region(self, name: str, kind: RegionKind = RegionKind.COUNTRY) -> str:
        region = Region(name=name, kind=kind)
        self.db.add(region)
        await self.db.commit()
        return region.id

    async def link_region(
        self, entry_id: str, region_id: str, role: RegionRole = RegionRole.SUBJECT
    ) -> None:
        await self.db.execute(
            insert(news_entry_regions).values(
                news_entry_id=entry_id, region_id=region_id, role=role
            )
        )
        await self.db.commit()

    async def link_entity(self, entry_id: str, name: str) -> str:
        entity_ids = await get_or_create_entities([name], self.db)
        await link_entities_to_news_entry(entry_id, list(entity_ids.values()), self.db)
        return next(iter(entity_ids.values()))


def candidate_row(
    item_id: str,
    tag_id: str,
    *,
    candidate_id: str | None = None,
    publishers: int = 1,
    importance: float = 0.5,
    also_only: bool = False,
    earliest_hours: float = 2.0,
    latest_hours: float = 1.0,
    story_id: str | None = None,
) -> StoryCandidateRow:
    now = datetime.now(UTC)
    return StoryCandidateRow(
        item_id=item_id,
        story_id=story_id or item_id,
        candidate_id=candidate_id or item_id,
        tag_id=tag_id,
        publisher_count=publishers,
        importance=importance,
        also_only=also_only,
        earliest_entry_at=now - timedelta(hours=earliest_hours),
        latest_entry_at=now - timedelta(hours=latest_hours),
    )
