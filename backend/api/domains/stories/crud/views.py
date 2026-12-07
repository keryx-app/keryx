"""Read views over stories: whether a story or update exists, story overviews
(for markers), the story page, and update/story id lookups."""

from collections import defaultdict

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.types import (
    StoryOverviewItem,
    StoryOverviewUpdateItem,
    StoryPageArticleItem,
    StoryPageItem,
    StoryPageUpdateItem,
)
from infrastructure.models.news import (
    NewsEntryModel,
    NewsFeed,
    NewsSource,
    Story,
    StoryUpdate,
    Tag,
)


async def story_update_exists(update_id: str, db: AsyncSession) -> bool:
    """Whether `update_id` is a story update id -- the id a feed or Top stories
    item carries. Used by the reader-event service for its 404."""
    stmt = select(exists().where(StoryUpdate.id == update_id))
    result = await db.execute(stmt)
    return result.scalar_one()


async def story_exists(story_id: str, db: AsyncSession) -> bool:
    """Whether a `stories` row with this id exists, so the story bookmark
    service can 404 an unknown id instead of hitting the foreign key."""
    stmt = select(exists().where(Story.id == story_id))
    return bool((await db.execute(stmt)).scalar())


async def select_story_overviews(
    update_ids: list[str], db: AsyncSession
) -> dict[str, StoryOverviewItem]:
    """For each update in `update_ids`, its story's title and all of the
    story's updates. Updates without articles are left out, and so are ids
    that aren't updates."""
    if not update_ids:
        return {}
    story_of = dict(
        (
            await db.execute(
                select(StoryUpdate.id, StoryUpdate.story_id).where(
                    StoryUpdate.id.in_(update_ids)
                )
            )
        ).all()
    )
    if not story_of:
        return {}
    story_ids = sorted(set(story_of.values()))
    titles = dict(
        (
            await db.execute(
                select(Story.id, Story.title).where(Story.id.in_(story_ids))
            )
        ).all()
    )
    rows = (
        await db.execute(
            select(
                StoryUpdate.story_id,
                StoryUpdate.id,
                StoryUpdate.headline,
                StoryUpdate.first_entry_at,
                NewsEntryModel.title,
            )
            .join(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
            .where(StoryUpdate.story_id.in_(story_ids))
            .order_by(NewsEntryModel.date.desc(), NewsEntryModel.id)
        )
    ).all()
    updates: dict[str, dict[str, StoryOverviewUpdateItem]] = defaultdict(dict)
    for story_id, update_id, headline, first_entry_at, title in rows:
        # Rows come newest article first, so the first title seen is the
        # update's newest article.
        updates[story_id].setdefault(
            update_id,
            StoryOverviewUpdateItem(
                id=update_id, headline=headline or title, first_entry_at=first_entry_at
            ),
        )
    overviews = {
        story_id: StoryOverviewItem(
            story_id=story_id,
            title=titles.get(story_id),
            updates=sorted(
                updates[story_id].values(), key=lambda u: (u.first_entry_at, u.id)
            ),
        )
        for story_id in story_ids
        if updates.get(story_id)
    }
    return {
        update_id: overviews[story_id]
        for update_id, story_id in story_of.items()
        if story_id in overviews
    }


async def select_story_page(story_id: str, db: AsyncSession) -> StoryPageItem | None:
    """A story with every update and article, for its landing page. `None`
    when the story doesn't exist. Updates without articles are left out."""
    story = (
        await db.execute(
            select(Story.id, Story.title, Story.tldr).where(Story.id == story_id)
        )
    ).one_or_none()
    if story is None:
        return None
    rows = (
        await db.execute(
            select(
                StoryUpdate,
                Tag.title,
                NewsEntryModel.id,
                NewsEntryModel.title,
                NewsEntryModel.url,
                NewsEntryModel.date,
                NewsSource.name,
                NewsSource.is_paywalled,
            )
            .join(Tag, Tag.id == StoryUpdate.tag_id)
            .join(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
            .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
            .join(NewsSource, NewsSource.id == NewsFeed.news_source_id)
            .where(StoryUpdate.story_id == story_id)
            .order_by(NewsEntryModel.date.desc(), NewsEntryModel.id)
        )
    ).all()
    updates: dict[str, StoryPageUpdateItem] = {}
    for (
        story_update,
        tag_title,
        entry_id,
        title,
        url,
        date,
        publisher,
        paywalled,
    ) in rows:
        page_update = updates.setdefault(
            story_update.id,
            StoryPageUpdateItem(
                id=story_update.id,
                tag_id=story_update.tag_id,
                tag_title=tag_title,
                headline=story_update.headline,
                summary=story_update.summary,
                summary_generated_at=story_update.summary_generated_at,
                summary_failed_at=story_update.summary_failed_at,
                first_entry_at=story_update.first_entry_at,
                latest_entry_at=story_update.latest_entry_at,
                articles=[],
            ),
        )
        page_update.articles.append(
            StoryPageArticleItem(
                id=entry_id,
                title=title,
                url=url,
                date=date,
                publisher=publisher,
                is_paywalled=paywalled,
            )
        )
    return StoryPageItem(
        id=story.id,
        title=story.title,
        tldr=story.tldr,
        updates=sorted(updates.values(), key=lambda u: (u.first_entry_at, u.id)),
    )


async def select_story_update_ids_of_entries(
    entry_ids: list[str], db: AsyncSession
) -> dict[str, str]:
    """Each entry's story update id. Entries without an update are left
    out."""
    if not entry_ids:
        return {}
    rows = await db.execute(
        select(NewsEntryModel.id, NewsEntryModel.story_update_id).where(
            NewsEntryModel.id.in_(entry_ids),
            NewsEntryModel.story_update_id.is_not(None),
        )
    )
    return dict(rows.all())


async def select_story_ids_of_updates(
    update_ids: list[str], db: AsyncSession
) -> dict[str, list[str]]:
    """The stories `update_ids` belong to, each with its updates from
    `update_ids`, sorted. Ids that aren't updates are left out."""
    if not update_ids:
        return {}
    rows = await db.execute(
        select(StoryUpdate.story_id, StoryUpdate.id).where(
            StoryUpdate.id.in_(update_ids)
        )
    )
    stories: dict[str, list[str]] = defaultdict(list)
    for story_id, update_id in rows.all():
        stories[story_id].append(update_id)
    return {story_id: sorted(ids) for story_id, ids in stories.items()}
