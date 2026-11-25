"""Per-reader scoring queries for the Briefing (KER-176): each candidate
article's affinity for one user, and the facts that explain it."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import build_item_ids_with_entities_query
from api.crud.news_scoring import (
    build_affinity_expression,
    build_explicit_affinity_expression,
    select_positive_region_ids,
)
from api.crud.story_candidates import build_active_story_filter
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
from infrastructure.models.user import (
    EntityRule,
    TagPreference,
    UserEntityPreference,
    selected_tags,
)


class EntryAffinityRow(BaseModel):
    entry_id: str
    item_id: str
    affinity: float
    explicit_affinity: float
    date: datetime


class EntryMatchRow(BaseModel):
    tags: list[str] = Field(default_factory=list)
    regions: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)


def _item_key():
    return func.coalesce(news_group_entries.c.news_group_id, NewsEntryModel.id)


def _entry_affinities_query(user_id: uuid.UUID) -> Select:
    """Tagged articles with their affinity, explicit affinity and story key.
    Callers narrow it to the stories they need."""
    affinity = func.coalesce(build_affinity_expression(user_id), 0.0)
    explicit_affinity = func.coalesce(build_explicit_affinity_expression(user_id), 0.0)
    return (
        select(
            NewsEntryModel.id,
            _item_key(),
            affinity,
            explicit_affinity,
            NewsEntryModel.date,
        )
        .select_from(NewsEntryModel)
        .join(news_entry_tags, news_entry_tags.c.news_entry_id == NewsEntryModel.id)
        .outerjoin(
            news_group_entries,
            news_group_entries.c.news_entry_id == NewsEntryModel.id,
        )
        .order_by(NewsEntryModel.id)
    )


async def _run_entry_affinities(
    stmt: Select, db: AsyncSession
) -> list[EntryAffinityRow]:
    result = await db.execute(stmt)
    return [
        EntryAffinityRow(
            entry_id=entry_id,
            item_id=item_id,
            affinity=score,
            explicit_affinity=explicit,
            date=date,
        )
        for entry_id, item_id, score, explicit, date in result.all()
    ]


async def select_candidate_entry_affinities(
    user_id: uuid.UUID, db: AsyncSession
) -> list[EntryAffinityRow]:
    """Affinity (no recency, see `build_affinity_expression`) of every tagged
    article belonging to a story in `story_candidates`, for `user_id`, and its
    explicit part without the learned signal
    (`build_explicit_affinity_expression`). `item_id` is the article's story:
    its group, or itself."""
    stmt = _entry_affinities_query(user_id).join(
        StoryCandidate, StoryCandidate.item_id == _item_key()
    )
    return await _run_entry_affinities(stmt, db)


async def select_active_entry_affinities(
    since: datetime, user_id: uuid.UUID, db: AsyncSession
) -> list[EntryAffinityRow]:
    """Like `select_candidate_entry_affinities`, but for every story active
    since `since` (`build_active_story_filter`) instead of the shared
    `story_candidates` table, which only covers the last 72 hours. Top
    stories uses it for week and month windows."""
    stmt = _entry_affinities_query(user_id).where(build_active_story_filter(since))
    return await _run_entry_affinities(stmt, db)


async def select_item_ids_with_entities(
    entity_ids: list[str], db: AsyncSession
) -> set[str]:
    """Item keys of every story with an article linked to any of
    `entity_ids`, across all history. Meant for a reader's few muted
    entities."""
    if not entity_ids:
        return set()
    result = await db.execute(build_item_ids_with_entities_query(entity_ids))
    return {row[0] for row in result.all()}


async def select_entry_match_facts(
    entry_ids: list[str], user_id: uuid.UUID, db: AsyncSession
) -> dict[str, EntryMatchRow]:
    """For each article in `entry_ids`, the facts that explain its match for
    `user_id`: its tag if the user set it to priority, its subject or involved
    regions the user set to priority, and the entities on it that the user
    follows (`follow` only: `less` and `mute` never explain a match).
    Names are sorted."""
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

    entities = await db.execute(
        select(news_entry_entities.c.news_entry_id, Entity.name)
        .join(Entity, Entity.id == news_entry_entities.c.entity_id)
        .join(
            UserEntityPreference,
            (UserEntityPreference.entity_id == news_entry_entities.c.entity_id)
            & (UserEntityPreference.user_id == user_id),
        )
        .where(
            news_entry_entities.c.news_entry_id.in_(entry_ids),
            UserEntityPreference.rule == EntityRule.FOLLOW,
        )
    )
    for entry_id, name in entities.all():
        facts[entry_id].entities.append(name)

    for row in facts.values():
        row.entities.sort()
        row.tags.sort()
        row.regions.sort()
    return facts


async def select_candidate_item_ids_with_entities(
    entity_ids: list[str], db: AsyncSession
) -> set[str]:
    """`story_candidates.item_id`s whose story has an article linked to any
    of `entity_ids`. The Briefing drops candidates holding one of them for
    a reader who muted those entities; the shared candidates table itself
    is never filtered per reader."""
    if not entity_ids:
        return set()
    stmt = select(StoryCandidate.item_id).where(
        StoryCandidate.item_id.in_(build_item_ids_with_entities_query(entity_ids))
    )
    result = await db.execute(stmt)
    return {row[0] for row in result.all()}
