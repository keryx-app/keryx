"""Data access for stories, their updates (`Story` / `StoryUpdate`) and the
per-entry embeddings that group articles into them. Called from
`api.services.grouping` and the feed.

A tagged article starts as a story of its own, keyed by the article's id.
Story matching (KER-221) then joins similar articles, across tags, into the
latest update of the story they match, and merges stories an article
bridges, keeping their updates.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import delete, distinct, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from api.crud.news_scoring import build_news_score_expression
from api.crud.story_bookmarks import move_story_bookmarks
from api.domains.news.types import NewsEntryItem, NewsEntryTagItem
from infrastructure.models.news import (
    ClassificationStatus,
    NewsEntryModel,
    NewsFeed,
    NewsSource,
    Story,
    StoryUpdate,
    Tag,
    news_entry_tags,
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


class NewsEntryGroupingInfo(BaseModel):
    id: str
    title: str
    content: str | None
    ingested_at: datetime
    classification_status: ClassificationStatus
    tag_id: str | None


async def select_news_entry_grouping_info(
    entry_id: str, db: AsyncSession
) -> NewsEntryGroupingInfo | None:
    """The subset of an entry's state `api.services.grouping` needs: whether
    it's CLASSIFIED, its tag (grouping's candidate-scoping key), and the
    text used to build its embedding."""
    stmt = (
        select(NewsEntryModel)
        .options(selectinload(NewsEntryModel.tags))
        .where(NewsEntryModel.id == entry_id)
    )
    entry = (await db.execute(stmt)).scalar_one_or_none()
    if entry is None:
        return None
    return NewsEntryGroupingInfo(
        id=entry.id,
        title=entry.title,
        content=entry.content,
        ingested_at=entry.ingested_at,
        classification_status=entry.classification_status,
        tag_id=entry.tag.id if entry.tag else None,
    )


async def set_news_entry_embedding(
    entry_id: str, embedding: list[float], db: AsyncSession
) -> None:
    """Sets `embedding` for a single entry, one commit per entry."""
    await db.execute(
        update(NewsEntryModel)
        .where(NewsEntryModel.id == entry_id)
        .values(embedding=embedding)
    )
    await db.commit()


class PoolEntryItem(BaseModel):
    id: str
    embedding: list[float]


async def select_grouping_pool(
    since: datetime, db: AsyncSession
) -> list[PoolEntryItem]:
    """Every embedded article ingested at or after `since` that belongs to a
    story, whatever its tag -- what `api.services.grouping` compares new
    articles against. Loaded once per grouping step."""
    stmt = select(NewsEntryModel.id, NewsEntryModel.embedding).where(
        NewsEntryModel.ingested_at >= since,
        NewsEntryModel.embedding.is_not(None),
        NewsEntryModel.story_update_id.is_not(None),
    )
    return [
        PoolEntryItem(id=entry_id, embedding=embedding)
        for entry_id, embedding in (await db.execute(stmt)).all()
    ]


class MatchedStoryItem(BaseModel):
    id: str
    created_at: datetime
    article_count: int
    # The matched articles that are in this story.
    matched_entry_ids: list[str]


async def select_stories_of_entries(
    entry_ids: list[str], db: AsyncSession
) -> list[MatchedStoryItem]:
    """The stories `entry_ids` currently belong to, each with its total
    article count and which of `entry_ids` it holds. Articles without an
    update are skipped."""
    if not entry_ids:
        return []
    matched = (
        await db.execute(
            select(NewsEntryModel.id, StoryUpdate.story_id)
            .join(StoryUpdate, StoryUpdate.id == NewsEntryModel.story_update_id)
            .where(NewsEntryModel.id.in_(entry_ids))
        )
    ).all()
    by_story: dict[str, list[str]] = defaultdict(list)
    for entry_id, story_id in matched:
        by_story[story_id].append(entry_id)
    if not by_story:
        return []
    stories = (
        await db.execute(
            select(Story.id, Story.created_at, func.count(NewsEntryModel.id))
            .join(StoryUpdate, StoryUpdate.story_id == Story.id)
            .join(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
            .where(Story.id.in_(by_story))
            .group_by(Story.id, Story.created_at)
        )
    ).all()
    return [
        MatchedStoryItem(
            id=story_id,
            created_at=created_at,
            article_count=count,
            matched_entry_ids=sorted(by_story[story_id]),
        )
        for story_id, created_at, count in stories
    ]


class LatestStoryUpdateItem(BaseModel):
    id: str
    headline: str | None
    article_count: int


async def select_latest_story_update(
    story_id: str, db: AsyncSession
) -> LatestStoryUpdateItem:
    """The story's most recent update (by its latest article), which a newly
    matched article joins."""
    stmt = (
        select(StoryUpdate.id, StoryUpdate.headline, func.count(NewsEntryModel.id))
        .outerjoin(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
        .where(StoryUpdate.story_id == story_id)
        .group_by(StoryUpdate.id)
        .order_by(StoryUpdate.latest_entry_at.desc(), StoryUpdate.id)
        .limit(1)
    )
    update_id, headline, count = (await db.execute(stmt)).one()
    return LatestStoryUpdateItem(id=update_id, headline=headline, article_count=count)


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


async def story_exists(story_id: str, db: AsyncSession) -> bool:
    """Whether a `stories` row with this id exists, so the story bookmark
    service can 404 an unknown id instead of hitting the foreign key."""
    stmt = select(exists().where(Story.id == story_id))
    return bool((await db.execute(stmt)).scalar())


async def update_story_title(story_id: str, title: str, db: AsyncSession) -> None:
    await db.execute(update(Story).where(Story.id == story_id).values(title=title))
    await db.commit()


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


class StoryEntryDateItem(BaseModel):
    id: str
    date: datetime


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


class ContextUpdateItem(BaseModel):
    """An update as the assignment sees it: dates and titles cover only its
    earlier articles, not the new ones."""

    id: str
    headline: str | None
    first_entry_at: datetime
    latest_entry_at: datetime
    # Titles of the update's earlier articles (not the new ones), newest first.
    article_titles: list[str]


class ContextArticleItem(BaseModel):
    id: str
    title: str
    source_name: str
    date: datetime
    content: str | None
    tag_id: str | None
    story_update_id: str


class StoryAssignmentContextItem(BaseModel):
    story_id: str
    title: str | None
    # The story's updates that hold earlier articles, oldest first.
    updates: list[ContextUpdateItem]
    # The new articles, oldest first.
    articles: list[ContextArticleItem]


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


async def add_entries_to_story_update(
    update_id: str, entry_ids: list[str], db: AsyncSession
) -> None:
    """Moves `entry_ids` into `update_id`, deleting the updates and stories
    they leave empty. Articles already in it are left as they are, so a
    retried grouping step converges."""
    await _move_entries(update_id, entry_ids, db)
    await db.commit()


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


class StoryOverviewUpdateItem(BaseModel):
    id: str
    # The update's headline, or its newest article's title when it has none.
    headline: str
    first_entry_at: datetime


class StoryOverviewItem(BaseModel):
    story_id: str
    title: str | None
    # Every update of the story, oldest first.
    updates: list[StoryOverviewUpdateItem]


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


class StoryPageArticleItem(BaseModel):
    id: str
    title: str
    url: str
    date: datetime
    publisher: str
    is_paywalled: bool


class StoryPageUpdateItem(BaseModel):
    id: str
    tag_id: str
    tag_title: str
    headline: str | None
    summary: str | None
    summary_generated_at: datetime | None
    summary_failed_at: datetime | None
    first_entry_at: datetime
    latest_entry_at: datetime
    # Newest first.
    articles: list[StoryPageArticleItem]


class StoryPageItem(BaseModel):
    id: str
    title: str | None
    # Oldest first.
    updates: list[StoryPageUpdateItem]


async def select_story_page(story_id: str, db: AsyncSession) -> StoryPageItem | None:
    """A story with every update and article, for its landing page. `None`
    when the story doesn't exist. Updates without articles are left out."""
    story = (
        await db.execute(select(Story.id, Story.title).where(Story.id == story_id))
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
