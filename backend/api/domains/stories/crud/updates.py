"""Writes to stories and their updates. A tagged article starts as a story of
its own, keyed by the article's id. Story matching (KER-221) then joins
similar articles, across tags, into the latest update of the story they match,
and merges stories an article bridges, keeping their updates.

Moving articles between updates can empty an update or a whole story. Every
write that can remove a story re-points its readers' bookmarks to the story
that absorbed it first, in the same transaction (`story_bookmarks.story_id`
cascades on delete)."""

import uuid
from collections.abc import Iterable

from sqlalchemy import delete, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.bookmarks import move_story_bookmarks
from infrastructure.models.news import (
    NewsEntryModel,
    Story,
    StoryUpdate,
    news_entry_tags,
)


async def merge_stories(
    surviving_story_id: str, absorbed_story_ids: list[str], db: AsyncSession
) -> None:
    """Moves every update of `absorbed_story_ids` into `surviving_story_id`
    (the updates keep their ids), moves their readers' bookmarks with them,
    deletes the absorbed stories, and refreshes the surviving story's
    activity."""
    if not absorbed_story_ids:
        return
    await db.execute(
        update(StoryUpdate)
        .where(StoryUpdate.story_id.in_(absorbed_story_ids))
        .values(story_id=surviving_story_id)
    )
    await move_story_bookmarks(surviving_story_id, absorbed_story_ids, db)
    await db.execute(delete(Story).where(Story.id.in_(absorbed_story_ids)))
    update_ids = (
        (
            await db.execute(
                select(StoryUpdate.id).where(StoryUpdate.story_id == surviving_story_id)
            )
        )
        .scalars()
        .all()
    )
    await _refresh_update_bounds(list(update_ids), db)
    await db.commit()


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


async def insert_story_update(
    headline: str, tag_id: str, entry_ids: list[str], db: AsyncSession
) -> str:
    """Creates a story with one update holding `entry_ids` (both share a new
    id), moving those articles out of the updates they were in and deleting
    the ones left empty. Returns the new update's id."""
    update_id = str(uuid.uuid4())
    await db.execute(pg_insert(Story).values(id=update_id, tag_id=tag_id))
    await db.execute(
        pg_insert(StoryUpdate).values(
            id=update_id, story_id=update_id, tag_id=tag_id, headline=headline
        )
    )
    await _move_entries(update_id, entry_ids, db)
    await db.commit()
    return update_id


async def insert_update_into_story(
    story_id: str,
    headline: str,
    tag_id: str,
    entry_ids: list[str],
    db: AsyncSession,
) -> str:
    """Creates a new update in an existing story holding `entry_ids`, moving
    them out of their updates and deleting the ones left empty. Returns the
    new update's id."""
    update_id = str(uuid.uuid4())
    await db.execute(
        pg_insert(StoryUpdate).values(
            id=update_id, story_id=story_id, tag_id=tag_id, headline=headline
        )
    )
    await _move_entries(update_id, entry_ids, db)
    await db.commit()
    return update_id


async def update_story_title(story_id: str, title: str, db: AsyncSession) -> None:
    """Writes the story's first title and stamps `title_updated_at`, which
    starts the overview's title cooldown (KER-283)."""
    await db.execute(
        update(Story)
        .where(Story.id == story_id)
        .values(title=title, title_updated_at=func.now())
    )
    await db.commit()


async def add_entries_to_story_update(
    update_id: str, entry_ids: list[str], db: AsyncSession
) -> None:
    """Moves `entry_ids` into `update_id`, deleting the updates and stories
    they leave empty. Articles already in it are left as they are, so a
    retried grouping step converges."""
    await _move_entries(update_id, entry_ids, db)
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
    """Makes every tagged entry that has no story update yet a story of its
    own, the way grouping does before it embeds an entry. Used by the e2e
    seed, whose entries are tagged directly and never pass through grouping.
    Safe to run repeatedly."""
    standalone = (
        await db.execute(
            select(NewsEntryModel.id, news_entry_tags.c.tag_id)
            .join(news_entry_tags, news_entry_tags.c.news_entry_id == NewsEntryModel.id)
            .where(NewsEntryModel.story_update_id.is_(None))
        )
    ).all()
    for entry_id, tag_id in standalone:
        await upsert_standalone_story_update(entry_id, tag_id, db)


async def _move_entries(update_id: str, entry_ids: list[str], db: AsyncSession) -> None:
    """Points `entry_ids` at `update_id`, deletes the updates and stories
    they leave empty (moving the emptied stories' bookmarks to `update_id`'s
    story), and refreshes the date bounds of `update_id` and of the updates
    they left. Doesn't commit."""
    previous_update_ids: list[str] = []
    if entry_ids:
        previous_update_ids = (
            (
                await db.execute(
                    select(NewsEntryModel.story_update_id)
                    .where(
                        NewsEntryModel.id.in_(entry_ids),
                        NewsEntryModel.story_update_id.is_not(None),
                        NewsEntryModel.story_update_id != update_id,
                    )
                    .distinct()
                )
            )
            .scalars()
            .all()
        )
        previous_update_ids = list(previous_update_ids)
        await db.execute(
            update(NewsEntryModel)
            .where(NewsEntryModel.id.in_(entry_ids))
            .values(story_update_id=update_id)
        )
        target_story_id = (
            await db.execute(
                select(StoryUpdate.story_id).where(StoryUpdate.id == update_id)
            )
        ).scalar_one()
        await _delete_empty_updates(previous_update_ids, target_story_id, db)
    await _refresh_update_bounds([update_id, *previous_update_ids], db)


async def _delete_empty_updates(
    update_ids: Iterable[str], successor_story_id: str, db: AsyncSession
) -> None:
    """Deletes the updates in `update_ids` that no article points to any
    more, then the stories left without updates. Their articles moved to
    `successor_story_id`, so their bookmarks move there first, as in a
    merge: a reader who saved a one-article story keeps it once the article
    joins a bigger story."""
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
    if not story_ids:
        return
    emptied_story_ids = (
        (
            await db.execute(
                select(Story.id).where(
                    Story.id.in_(story_ids),
                    ~exists().where(StoryUpdate.story_id == Story.id),
                )
            )
        )
        .scalars()
        .all()
    )
    if not emptied_story_ids:
        return
    await move_story_bookmarks(successor_story_id, list(emptied_story_ids), db)
    await db.execute(delete(Story).where(Story.id.in_(emptied_story_ids)))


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
    await refresh_story_activity((await db.execute(story_ids)).scalars().all(), db)


async def refresh_story_activity(story_ids: Iterable[str], db: AsyncSession) -> None:
    """Recomputes each story's `last_activity_at` from its updates. Doesn't
    commit."""
    activity = (
        select(
            StoryUpdate.story_id.label("story_id"),
            func.max(StoryUpdate.latest_entry_at).label("latest_at"),
        )
        .where(StoryUpdate.story_id.in_(list(story_ids)))
        .group_by(StoryUpdate.story_id)
        .subquery()
    )
    await db.execute(
        update(Story)
        .where(Story.id == activity.c.story_id)
        .values(last_activity_at=activity.c.latest_at)
    )
