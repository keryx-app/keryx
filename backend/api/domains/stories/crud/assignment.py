"""Reads update assignment and re-splitting need (KER-220, KER-223): stories
with new articles to place, stories to re-split, each story's article dates,
and the earlier updates and new articles the LLM sees."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from api.domains.stories.types import (
    ContextArticleItem,
    ContextUpdateItem,
    StoryAssignmentContextItem,
    StoryEntryDateItem,
)
from infrastructure.models.news import (
    NewsEntryModel,
    NewsFeed,
    NewsSource,
    Story,
    StoryUpdate,
    news_entry_tags,
)


async def select_stories_to_assign(
    entry_ids: list[str], db: AsyncSession
) -> dict[str, list[str]]:
    """The stories that `entry_ids` are in and that also hold at least one
    article not in `entry_ids` -- the ones whose new articles may report a
    new development. Maps each story id to its articles from `entry_ids`,
    sorted."""
    if not entry_ids:
        return {}
    rows = (
        await db.execute(
            select(StoryUpdate.story_id, NewsEntryModel.id)
            .join(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
            .where(NewsEntryModel.id.in_(entry_ids))
        )
    ).all()
    by_story: dict[str, list[str]] = defaultdict(list)
    for story_id, entry_id in rows:
        by_story[story_id].append(entry_id)
    if not by_story:
        return {}
    other = aliased(NewsEntryModel, name="other_articles")
    other_update = aliased(StoryUpdate, name="other_updates")
    with_older = (
        (
            await db.execute(
                select(other_update.story_id)
                .join(other, other.story_update_id == other_update.id)
                .where(
                    other_update.story_id.in_(by_story),
                    other.id.notin_(entry_ids),
                )
                .distinct()
            )
        )
        .scalars()
        .all()
    )
    return {story_id: sorted(by_story[story_id]) for story_id in sorted(with_older)}


async def select_stories_to_resplit(since: datetime, db: AsyncSession) -> list[str]:
    """Stories active since `since` that still have a single update holding
    two or more articles -- the ones the re-split backfill replays. Most
    recently active first."""
    counts = (
        select(
            StoryUpdate.story_id.label("story_id"),
            func.count(distinct(StoryUpdate.id)).label("updates"),
            func.count(NewsEntryModel.id).label("articles"),
        )
        .join(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
        .group_by(StoryUpdate.story_id)
        .subquery()
    )
    stmt = (
        select(Story.id)
        .join(counts, counts.c.story_id == Story.id)
        .where(
            Story.last_activity_at >= since,
            counts.c.updates == 1,
            counts.c.articles >= 2,
        )
        .order_by(Story.last_activity_at.desc(), Story.id)
    )
    return list((await db.execute(stmt)).scalars().all())


async def select_story_entry_dates(
    story_id: str, db: AsyncSession
) -> list[StoryEntryDateItem]:
    """Every article in the story with its date, oldest first."""
    stmt = (
        select(NewsEntryModel.id, NewsEntryModel.date)
        .join(StoryUpdate, StoryUpdate.id == NewsEntryModel.story_update_id)
        .where(StoryUpdate.story_id == story_id)
        .order_by(NewsEntryModel.date, NewsEntryModel.id)
    )
    return [
        StoryEntryDateItem(id=entry_id, date=date)
        for entry_id, date in (await db.execute(stmt)).all()
    ]


async def select_story_assignment_context(
    story_id: str,
    new_entry_ids: list[str],
    db: AsyncSession,
    ignore_entry_ids: Iterable[str] = (),
) -> StoryAssignmentContextItem | None:
    """Everything the update assignment needs for one story: its title, its
    updates that hold earlier articles (with those articles' titles), and
    the new articles. Articles in `ignore_entry_ids` are left out entirely,
    so a replay can hide articles it hasn't reached yet. `None` when the
    story no longer exists."""
    story = (
        await db.execute(select(Story.title).where(Story.id == story_id))
    ).one_or_none()
    if story is None:
        return None
    rows = (
        await db.execute(
            select(
                StoryUpdate,
                NewsEntryModel.id,
                NewsEntryModel.title,
                NewsEntryModel.date,
                NewsEntryModel.content,
                news_entry_tags.c.tag_id,
                NewsSource.name,
            )
            .join(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
            .join(NewsFeed, NewsFeed.id == NewsEntryModel.news_feed_id)
            .join(NewsSource, NewsSource.id == NewsFeed.news_source_id)
            .outerjoin(
                news_entry_tags, news_entry_tags.c.news_entry_id == NewsEntryModel.id
            )
            .where(StoryUpdate.story_id == story_id)
            .order_by(NewsEntryModel.date.desc(), NewsEntryModel.id)
        )
    ).all()
    new_ids = set(new_entry_ids)
    ignored = set(ignore_entry_ids)
    updates: dict[str, ContextUpdateItem] = {}
    articles: dict[str, ContextArticleItem] = {}
    for story_update, entry_id, title, date, content, tag_id, source in rows:
        if entry_id in ignored:
            continue
        if entry_id in new_ids:
            articles.setdefault(
                entry_id,
                ContextArticleItem(
                    id=entry_id,
                    title=title,
                    source_name=source,
                    date=date,
                    content=content,
                    tag_id=tag_id,
                    story_update_id=story_update.id,
                ),
            )
            continue
        # Rows come newest first, so the first earlier article seen is the
        # update's latest one and each later row can only be older.
        context = updates.setdefault(
            story_update.id,
            ContextUpdateItem(
                id=story_update.id,
                headline=story_update.headline,
                first_entry_at=date,
                latest_entry_at=date,
                article_titles=[],
            ),
        )
        context.first_entry_at = date
        if title not in context.article_titles:
            context.article_titles.append(title)
    return StoryAssignmentContextItem(
        story_id=story_id,
        title=story.title,
        updates=sorted(updates.values(), key=lambda u: (u.first_entry_at, u.id)),
        articles=sorted(articles.values(), key=lambda a: (a.date, a.id)),
    )


async def select_story_update_article_titles(
    update_id: str, db: AsyncSession
) -> list[str]:
    stmt = select(NewsEntryModel.title).where(
        NewsEntryModel.story_update_id == update_id
    )
    return list((await db.execute(stmt)).scalars().all())


async def select_story_update_id_by_headline(
    headline: str, db: AsyncSession
) -> str | None:
    stmt = select(StoryUpdate.id).where(StoryUpdate.headline == headline).limit(1)
    return (await db.execute(stmt)).scalar_one_or_none()
