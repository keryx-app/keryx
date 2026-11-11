"""Per-reader scoring queries for the Briefing (KER-176): each candidate
article's affinity for one user, and the facts that explain it."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news_scoring import (
    build_affinity_expression,
    select_positive_entity_ids,
    select_positive_region_ids,
)
from infrastructure.models.news import (
    Entity,
    NewsEntryModel,
    Region,
    RegionRole,
    StoryCandidate,
    Tag,
    news_entry_entities,
    news_entry_regions,
    news_entry_tags,
    news_group_entries,
)
from infrastructure.models.user import TagPreference, selected_tags


class EntryAffinityRow(BaseModel):
    entry_id: str
    item_id: str
    affinity: float
    date: datetime


class EntryMatchRow(BaseModel):
    tags: list[str] = Field(default_factory=list)
    regions: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)


async def select_candidate_entry_affinities(
    user_id: uuid.UUID, db: AsyncSession
) -> list[EntryAffinityRow]:
    """Affinity (no recency, see `build_affinity_expression`) of every tagged
    article belonging to a story in `story_candidates`, for `user_id`.
    `item_id` is the article's story: its group, or itself."""
    item_key = func.coalesce(news_group_entries.c.news_group_id, NewsEntryModel.id)
    affinity = func.coalesce(build_affinity_expression(user_id), 0.0)
    stmt = (
        select(NewsEntryModel.id, item_key, affinity, NewsEntryModel.date)
        .select_from(NewsEntryModel)
        .join(news_entry_tags, news_entry_tags.c.news_entry_id == NewsEntryModel.id)
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .join(StoryCandidate, StoryCandidate.item_id == item_key)
        .order_by(NewsEntryModel.id)
    )
    result = await db.execute(stmt)
    return [
        EntryAffinityRow(entry_id=entry_id, item_id=item_id, affinity=score, date=date)
        for entry_id, item_id, score, date in result.all()
    ]


async def select_entry_match_facts(
    entry_ids: list[str], user_id: uuid.UUID, db: AsyncSession
) -> dict[str, EntryMatchRow]:
    """For each article in `entry_ids`: its tag if `user_id` set it to
    priority, its subject or involved regions with positive personal weight,
    and its entities with a positive net vote. These are the positive
    contributors to its affinity. Names are sorted."""
    if not entry_ids:
        return {}
    facts = {entry_id: EntryMatchRow() for entry_id in entry_ids}

    tags = await db.execute(
        select(news_entry_tags.c.news_entry_id, Tag.title)
        .join(Tag, Tag.id == news_entry_tags.c.tag_id)
        .join(
            selected_tags,
            (selected_tags.c.tag_id == news_entry_tags.c.tag_id)
            & (selected_tags.c.user_id == user_id),
        )
        .where(
            news_entry_tags.c.news_entry_id.in_(entry_ids),
            selected_tags.c.preference == TagPreference.PRIORITY,
        )
    )
    for entry_id, title in tags.all():
        facts[entry_id].tags.append(title)

    region_ids = await select_positive_region_ids(user_id, db)
    if region_ids:
        regions = await db.execute(
            select(news_entry_regions.c.news_entry_id, Region.name)
            .join(Region, Region.id == news_entry_regions.c.region_id)
            .where(
                news_entry_regions.c.news_entry_id.in_(entry_ids),
                news_entry_regions.c.region_id.in_(region_ids),
                news_entry_regions.c.role.in_(
                    [RegionRole.SUBJECT, RegionRole.INVOLVED]
                ),
            )
        )
        for entry_id, name in regions.all():
            facts[entry_id].regions.append(name)

    entity_ids = await select_positive_entity_ids(user_id, db)
    if entity_ids:
        entities = await db.execute(
            select(news_entry_entities.c.news_entry_id, Entity.name)
            .join(Entity, Entity.id == news_entry_entities.c.entity_id)
            .where(
                news_entry_entities.c.news_entry_id.in_(entry_ids),
                news_entry_entities.c.entity_id.in_(entity_ids),
            )
        )
        for entry_id, name in entities.all():
            facts[entry_id].entities.append(name)

    for row in facts.values():
        row.tags.sort()
        row.regions.sort()
        row.entities.sort()
    return facts
