"""Test-data helpers shared by the briefing integration tests (KER-176)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import insert

from api.crud.entities import get_or_create_entities, link_entities_to_news_entry
from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
)
from api.crud.news_groups import create_news_group
from api.crud.stories import (
    sync_story_update_with_group,
    upsert_standalone_story_update,
)
from api.crud.story_candidates import StoryCandidateRow, replace_story_candidates
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from infrastructure.models.news import (
    FeedType,
    Region,
    RegionKind,
    RegionRole,
    news_entry_regions,
)


class BriefingWorld:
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
            category = await insert_tag_category("Briefing Category", self.db)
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
        external_id = f"briefing-ext-{self._next()}"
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
        group_id = await create_news_group(title, tag_id, entry_ids, self.db)
        await sync_story_update_with_group(group_id, self.db)
        return group_id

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

    async def candidates(self, rows: list[StoryCandidateRow]) -> None:
        await replace_story_candidates(rows, datetime.now(UTC), self.db)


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
) -> StoryCandidateRow:
    now = datetime.now(UTC)
    return StoryCandidateRow(
        item_id=item_id,
        candidate_id=candidate_id or item_id,
        tag_id=tag_id,
        publisher_count=publishers,
        importance=importance,
        also_only=also_only,
        earliest_entry_at=now - timedelta(hours=earliest_hours),
        latest_entry_at=now - timedelta(hours=latest_hours),
    )
