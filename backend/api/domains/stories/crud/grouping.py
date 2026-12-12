"""Reads and writes story matching needs: an entry's grouping state and
embedding, the recent candidate pool, the stories of given entries, what the
"same story?" check shows of them, and a story's latest update."""

from collections import defaultdict
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.domains.stories.types import (
    EmbeddingTextItem,
    LatestStoryUpdateItem,
    MatchCandidateItem,
    MatchedStoryItem,
    NewsEntryGroupingInfo,
    PoolEntryItem,
)
from infrastructure.models.news import (
    ClassificationStatus,
    NewsEntryModel,
    Story,
    StoryUpdate,
)


async def select_news_entry_grouping_info(
    entry_id: str, db: AsyncSession
) -> NewsEntryGroupingInfo | None:
    """The subset of an entry's state `api.domains.stories.service.grouping` needs:
    whether it's CLASSIFIED, its tag, and the headline and RSS summary its
    embedding is built from."""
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
        summary=entry.summary,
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


async def select_grouping_pool(
    since: datetime, db: AsyncSession
) -> list[PoolEntryItem]:
    """Every embedded article ingested at or after `since` that belongs to a
    story, whatever its tag -- what `api.domains.stories.service.grouping` compares new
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


async def select_unembedded_entry_ids(since: datetime, db: AsyncSession) -> list[str]:
    """CLASSIFIED articles ingested at or after `since` that are in a story
    but have no embedding: story matching made them a story of their own,
    then failed to embed them. Oldest first."""
    stmt = (
        select(NewsEntryModel.id)
        .where(
            NewsEntryModel.ingested_at >= since,
            NewsEntryModel.classification_status == ClassificationStatus.CLASSIFIED,
            NewsEntryModel.embedding.is_(None),
            NewsEntryModel.story_update_id.is_not(None),
        )
        .order_by(NewsEntryModel.ingested_at, NewsEntryModel.id)
    )
    return list((await db.execute(stmt)).scalars().all())


async def select_story_entry_ids(since: datetime, db: AsyncSession) -> list[str]:
    """CLASSIFIED articles ingested at or after `since` that are in a story,
    whether embedded or not. Oldest first."""
    stmt = (
        select(NewsEntryModel.id)
        .where(
            NewsEntryModel.ingested_at >= since,
            NewsEntryModel.classification_status == ClassificationStatus.CLASSIFIED,
            NewsEntryModel.story_update_id.is_not(None),
        )
        .order_by(NewsEntryModel.ingested_at, NewsEntryModel.id)
    )
    return list((await db.execute(stmt)).scalars().all())


async def select_embedding_texts(
    entry_ids: list[str], db: AsyncSession
) -> list[EmbeddingTextItem]:
    """The headline and summary of each of `entry_ids` that exists, in the
    order given."""
    if not entry_ids:
        return []
    rows = (
        await db.execute(
            select(
                NewsEntryModel.id, NewsEntryModel.title, NewsEntryModel.summary
            ).where(NewsEntryModel.id.in_(entry_ids))
        )
    ).all()
    by_id = {
        entry_id: EmbeddingTextItem(id=entry_id, title=title, summary=summary)
        for entry_id, title, summary in rows
    }
    return [by_id[entry_id] for entry_id in entry_ids if entry_id in by_id]


async def set_news_entry_embeddings(
    embeddings: dict[str, list[float]], db: AsyncSession
) -> None:
    """Sets the embedding of each article in `embeddings`, in one commit."""
    for entry_id, embedding in embeddings.items():
        await db.execute(
            update(NewsEntryModel)
            .where(NewsEntryModel.id == entry_id)
            .values(embedding=embedding)
        )
    await db.commit()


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


async def select_match_candidates(
    story_ids: list[str], updates_per_story: int, db: AsyncSession
) -> list[MatchCandidateItem]:
    """What the "same story?" check shows of each story in `story_ids`, in
    that order: its title and its `updates_per_story` latest updates (by
    latest article), each by headline or, without one, its newest article's
    title. Stories that no longer exist are left out."""
    if not story_ids:
        return []
    titles = dict(
        (
            await db.execute(
                select(Story.id, Story.title).where(Story.id.in_(story_ids))
            )
        ).all()
    )
    updates = (
        await db.execute(
            select(StoryUpdate.story_id, StoryUpdate.id, StoryUpdate.headline)
            .where(StoryUpdate.story_id.in_(titles))
            .order_by(StoryUpdate.latest_entry_at.desc(), StoryUpdate.id)
        )
    ).all()
    latest: dict[str, list[tuple[str, str | None]]] = defaultdict(list)
    for story_id, update_id, headline in updates:
        if len(latest[story_id]) < updates_per_story:
            latest[story_id].append((update_id, headline))

    headless = [
        update_id
        for picked in latest.values()
        for update_id, headline in picked
        if not headline
    ]
    newest_titles: dict[str, str] = {}
    if headless:
        rows = (
            await db.execute(
                select(NewsEntryModel.story_update_id, NewsEntryModel.title)
                .where(NewsEntryModel.story_update_id.in_(headless))
                .order_by(NewsEntryModel.date.desc(), NewsEntryModel.id)
            )
        ).all()
        for update_id, title in rows:
            newest_titles.setdefault(update_id, title)

    return [
        MatchCandidateItem(
            story_id=story_id,
            title=titles[story_id],
            update_headlines=[
                headline or newest_titles[update_id]
                for update_id, headline in latest[story_id]
                if headline or update_id in newest_titles
            ],
        )
        for story_id in story_ids
        if story_id in titles
    ]
