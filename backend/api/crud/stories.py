"""Data access for stories and their updates (`Story` / `StoryUpdate`).

Until story matching replaces grouping (KER-221), these tables mirror
`news_groups` 1:1: every group is one story with one update (all three share
the group's id), and every tagged entry outside a group is one story with one
update (sharing the entry's id). `api.services.grouping` keeps the mirror in
step with each grouping decision, and `insert_missing_story_updates` fills in
anything that was never mirrored (seeded data, rows from before KER-217).
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable

from pydantic import BaseModel
from sqlalchemy import delete, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.crud.news import NewsEntryItem, NewsEntryTagItem
from api.crud.news_scoring import build_news_score_expression
from infrastructure.models.news import (
    NewsEntryModel,
    NewsFeed,
    NewsGroup,
    Story,
    StoryUpdate,
    Tag,
    news_entry_tags,
    news_group_entries,
)


class StoryUpdateItem(BaseModel):
    """A story update with its articles, for the feed (`GET /news`).
    `headline` is NULL when the update has no headline of its own yet."""

    id: str
    headline: str | None
    tag: NewsEntryTagItem
    entries: list[NewsEntryItem]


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


async def upsert_standalone_story_update(
    entry_id: str, tag_id: str, db: AsyncSession
) -> None:
    """Makes `entry_id` a story of its own with a single update, both keyed by
    the entry's id, unless the entry already belongs to another update (it
    was grouped). Re-running it refreshes the tag, so a re-tagged entry's
    update follows it."""
    entry = (
        await db.execute(
            select(NewsEntryModel.date, NewsEntryModel.story_update_id).where(
                NewsEntryModel.id == entry_id
            )
        )
    ).one_or_none()
    if entry is None:
        return
    entry_date, current_update_id = entry
    if current_update_id is not None and current_update_id != entry_id:
        return

    await db.execute(
        pg_insert(Story)
        .values(id=entry_id, tag_id=tag_id, last_activity_at=entry_date)
        .on_conflict_do_update(index_elements=[Story.id], set_={"tag_id": tag_id})
    )
    await db.execute(
        pg_insert(StoryUpdate)
        .values(
            id=entry_id,
            story_id=entry_id,
            tag_id=tag_id,
            first_entry_at=entry_date,
            latest_entry_at=entry_date,
        )
        .on_conflict_do_update(index_elements=[StoryUpdate.id], set_={"tag_id": tag_id})
    )
    await db.execute(
        update(NewsEntryModel)
        .where(NewsEntryModel.id == entry_id)
        .values(story_update_id=entry_id)
    )
    await db.commit()


async def sync_story_update_with_group(group_id: str, db: AsyncSession) -> None:
    """Mirrors `group_id` into a story and update with the same id: copies
    the group's tag and title (as the update's headline), points every
    member at the update, and deletes the updates and stories its members
    left behind once they're empty (their standalone updates, or the
    updates of groups merged into this one). Idempotent, so it converges
    after a partial failure or a retried grouping step."""
    group = (
        await db.execute(
            select(NewsGroup.tag_id, NewsGroup.title, NewsGroup.created_at).where(
                NewsGroup.id == group_id
            )
        )
    ).one_or_none()
    if group is None:
        return
    tag_id, title, created_at = group

    member_ids = select(news_group_entries.c.news_entry_id).where(
        news_group_entries.c.news_group_id == group_id
    )
    previous_update_ids = (
        (
            await db.execute(
                select(NewsEntryModel.story_update_id)
                .where(
                    NewsEntryModel.id.in_(member_ids),
                    NewsEntryModel.story_update_id.is_not(None),
                    NewsEntryModel.story_update_id != group_id,
                )
                .distinct()
            )
        )
        .scalars()
        .all()
    )

    await db.execute(
        pg_insert(Story)
        .values(id=group_id, tag_id=tag_id, created_at=created_at)
        .on_conflict_do_update(index_elements=[Story.id], set_={"tag_id": tag_id})
    )
    await db.execute(
        pg_insert(StoryUpdate)
        .values(
            id=group_id,
            story_id=group_id,
            tag_id=tag_id,
            headline=title,
            created_at=created_at,
        )
        .on_conflict_do_update(
            index_elements=[StoryUpdate.id],
            set_={"tag_id": tag_id, "headline": title},
        )
    )
    await db.execute(
        update(NewsEntryModel)
        .where(NewsEntryModel.id.in_(member_ids))
        .values(story_update_id=group_id)
    )
    await _delete_empty_updates(previous_update_ids, db)
    await _refresh_update_bounds([group_id], db)
    await db.commit()


async def update_story_update_headline(
    update_id: str, headline: str, db: AsyncSession
) -> None:
    await db.execute(
        update(StoryUpdate).where(StoryUpdate.id == update_id).values(headline=headline)
    )
    await db.commit()


async def reassign_story_tag(
    source_tag_id: str, target_tag_id: str, db: AsyncSession
) -> None:
    """Repoints every story and update from `source_tag_id` to
    `target_tag_id`, for a tag merge."""
    await db.execute(
        update(Story).where(Story.tag_id == source_tag_id).values(tag_id=target_tag_id)
    )
    await db.execute(
        update(StoryUpdate)
        .where(StoryUpdate.tag_id == source_tag_id)
        .values(tag_id=target_tag_id)
    )
    await db.commit()


async def delete_stories_by_tag_id(tag_id: str, db: AsyncSession) -> int:
    """Deletes every update and story tagged `tag_id`, for a tag removed
    outright. Their articles are left in place with no update (the FK sets
    `story_update_id` to NULL). Returns the number of stories deleted."""
    await db.execute(delete(StoryUpdate).where(StoryUpdate.tag_id == tag_id))
    result = await db.execute(
        delete(Story)
        .where(
            or_(
                Story.tag_id == tag_id,
                ~exists().where(StoryUpdate.story_id == Story.id),
            )
        )
        .returning(Story.id)
    )
    deleted = len(result.all())
    await db.commit()
    return deleted


async def insert_missing_story_updates(db: AsyncSession) -> None:
    """Mirrors every group, and every tagged entry outside a group, that
    has no story update yet, the same 1:1 way grouping does. Used by the
    e2e seed, whose groups and entries never pass through grouping. Safe to
    run repeatedly."""
    group_ids = (
        (
            await db.execute(
                select(NewsGroup.id).where(
                    ~exists().where(StoryUpdate.id == NewsGroup.id)
                )
            )
        )
        .scalars()
        .all()
    )
    for group_id in group_ids:
        await sync_story_update_with_group(group_id, db)

    standalone = (
        await db.execute(
            select(NewsEntryModel.id, news_entry_tags.c.tag_id)
            .join(news_entry_tags, news_entry_tags.c.news_entry_id == NewsEntryModel.id)
            .where(
                NewsEntryModel.story_update_id.is_(None),
                ~exists().where(
                    news_group_entries.c.news_entry_id == NewsEntryModel.id
                ),
            )
        )
    ).all()
    for entry_id, tag_id in standalone:
        await upsert_standalone_story_update(entry_id, tag_id, db)


async def _delete_empty_updates(update_ids: Iterable[str], db: AsyncSession) -> None:
    """Deletes the updates in `update_ids` that no article points to any
    more, then the stories left without updates."""
    update_ids = list(update_ids)
    if not update_ids:
        return
    story_ids = select(StoryUpdate.story_id).where(StoryUpdate.id.in_(update_ids))
    story_ids = (await db.execute(story_ids)).scalars().all()
    await db.execute(
        delete(StoryUpdate).where(
            StoryUpdate.id.in_(update_ids),
            ~exists().where(NewsEntryModel.story_update_id == StoryUpdate.id),
        )
    )
    if story_ids:
        await db.execute(
            delete(Story).where(
                Story.id.in_(story_ids),
                ~exists().where(StoryUpdate.story_id == Story.id),
            )
        )


async def _refresh_update_bounds(update_ids: list[str], db: AsyncSession) -> None:
    """Recomputes each update's first/latest article date from its articles,
    then its story's `last_activity_at` from the story's updates."""
    bounds = (
        select(
            NewsEntryModel.story_update_id.label("update_id"),
            func.min(NewsEntryModel.date).label("first_at"),
            func.max(NewsEntryModel.date).label("latest_at"),
        )
        .where(NewsEntryModel.story_update_id.in_(update_ids))
        .group_by(NewsEntryModel.story_update_id)
        .subquery()
    )
    await db.execute(
        update(StoryUpdate)
        .where(StoryUpdate.id == bounds.c.update_id)
        .values(first_entry_at=bounds.c.first_at, latest_entry_at=bounds.c.latest_at)
    )

    story_ids = select(StoryUpdate.story_id).where(StoryUpdate.id.in_(update_ids))
    activity = (
        select(
            StoryUpdate.story_id.label("story_id"),
            func.max(StoryUpdate.latest_entry_at).label("latest_at"),
        )
        .where(StoryUpdate.story_id.in_(story_ids))
        .group_by(StoryUpdate.story_id)
        .subquery()
    )
    await db.execute(
        update(Story)
        .where(Story.id == activity.c.story_id)
        .values(last_activity_at=activity.c.latest_at)
    )
