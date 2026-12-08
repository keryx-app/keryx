"""SQL for the story overview (KER-282, KER-283): which stories a run
touched, their update counts, what the overview prompt shows, and storing
the TLDR and a revised title.
`api.domains.stories.rules.overview_rules` owns the rules."""

from collections import defaultdict
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.rules.overview_rules import TITLES_PER_UPDATE
from api.domains.stories.types import (
    OverviewContextItem,
    OverviewStateItem,
    OverviewUpdateItem,
)
from infrastructure.models.news import NewsEntryModel, Story, StoryUpdate


async def select_story_ids_of_entries(
    entry_ids: list[str], db: AsyncSession
) -> list[str]:
    """The stories holding any of `entry_ids`, sorted."""
    if not entry_ids:
        return []
    stmt = (
        select(StoryUpdate.story_id)
        .join(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
        .where(NewsEntryModel.id.in_(entry_ids))
        .distinct()
        .order_by(StoryUpdate.story_id)
    )
    return list((await db.execute(stmt)).scalars().all())


async def select_active_story_ids(since: datetime, db: AsyncSession) -> list[str]:
    """The stories with an article from `since` on, sorted."""
    stmt = select(Story.id).where(Story.last_activity_at >= since).order_by(Story.id)
    return list((await db.execute(stmt)).scalars().all())


async def select_overview_states(
    story_ids: list[str], db: AsyncSession
) -> list[OverviewStateItem]:
    """Each story's update count and the count its overview was written
    for, in story id order. Ids that aren't stories are left out."""
    if not story_ids:
        return []
    counts = (
        select(
            StoryUpdate.story_id.label("story_id"),
            func.count(StoryUpdate.id).label("updates"),
        )
        .where(StoryUpdate.story_id.in_(story_ids))
        .group_by(StoryUpdate.story_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(Story.id, counts.c.updates, Story.overview_update_count)
            .join(counts, counts.c.story_id == Story.id)
            .order_by(Story.id)
        )
    ).all()
    return [
        OverviewStateItem(
            story_id=story_id,
            update_count=update_count,
            overview_update_count=overview_update_count,
        )
        for story_id, update_count, overview_update_count in rows
    ]


async def select_overview_context(
    story_id: str, db: AsyncSession
) -> OverviewContextItem | None:
    """The story's title, current TLDR and every update oldest first, with
    a few article titles for the updates that have no headline. `None` when
    the story no longer exists."""
    story = (
        await db.execute(
            select(
                Story.title,
                Story.title_updated_at,
                Story.tldr,
                Story.overview_update_count,
            ).where(Story.id == story_id)
        )
    ).one_or_none()
    if story is None:
        return None
    title, title_updated_at, tldr, overview_update_count = story

    updates = (
        await db.execute(
            select(StoryUpdate.id, StoryUpdate.headline, StoryUpdate.first_entry_at)
            .where(StoryUpdate.story_id == story_id)
            .order_by(StoryUpdate.first_entry_at, StoryUpdate.id)
        )
    ).all()

    headless = [update_id for update_id, headline, _ in updates if not headline]
    titles: dict[str, list[str]] = defaultdict(list)
    if headless:
        rows = (
            await db.execute(
                select(NewsEntryModel.story_update_id, NewsEntryModel.title)
                .where(NewsEntryModel.story_update_id.in_(headless))
                .order_by(NewsEntryModel.date.desc(), NewsEntryModel.id)
            )
        ).all()
        for update_id, article_title in rows:
            own = titles[update_id]
            if len(own) < TITLES_PER_UPDATE and article_title not in own:
                own.append(article_title)

    return OverviewContextItem(
        story_id=story_id,
        title=title,
        title_updated_at=title_updated_at,
        tldr=tldr,
        overview_update_count=overview_update_count,
        updates=[
            OverviewUpdateItem(
                headline=headline,
                first_entry_at=first_entry_at,
                article_titles=titles.get(update_id, []),
            )
            for update_id, headline, first_entry_at in updates
        ],
    )


async def update_story_overview(
    story_id: str,
    tldr: str | None,
    update_count: int,
    db: AsyncSession,
    new_title: str | None = None,
) -> None:
    """Stores the story's TLDR and the update count it was written for and,
    when given, its new title (stamping `title_updated_at`), then commits."""
    values: dict[str, object] = {"tldr": tldr, "overview_update_count": update_count}
    if new_title is not None:
        values |= {"title": new_title, "title_updated_at": func.now()}
    await db.execute(update(Story).where(Story.id == story_id).values(**values))
    await db.commit()
