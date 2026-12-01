"""SQL for breaking news on story updates (KER-261): the updates waiting
for a verdict, writing verdicts, and the "actively breaking" condition
other domains filter and score with."""

from collections import defaultdict
from datetime import datetime

from sqlalchemy import and_, exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from api.domains.stories.rules.breaking_rules import (
    BREAKING_WINDOW,
    TITLES_PER_UPDATE,
)
from api.domains.stories.types import BreakingCandidateItem
from infrastructure.models.news import NewsEntryModel, Story, StoryUpdate

EARLIER_HEADLINES = 3


def build_actively_breaking_condition(now: datetime) -> ColumnElement[bool]:
    """True for a `StoryUpdate` row that is breaking and whose first
    article is under `BREAKING_WINDOW` old at `now`. The SQL twin of
    `breaking_rules.is_actively_breaking`."""
    return and_(
        StoryUpdate.is_breaking.is_(True),
        StoryUpdate.first_entry_at > now - BREAKING_WINDOW,
    )


async def select_breaking_candidates(
    since: datetime, limit: int, db: AsyncSession
) -> list[BreakingCandidateItem]:
    """Updates with at least one article that nobody has judged yet and
    whose first article is at or after `since`, newest first, with what the
    breaking prompt shows for each."""
    has_articles = exists().where(NewsEntryModel.story_update_id == StoryUpdate.id)
    rows = (
        await db.execute(
            select(
                StoryUpdate.id,
                StoryUpdate.story_id,
                StoryUpdate.headline,
                StoryUpdate.first_entry_at,
                Story.title,
            )
            .join(Story, Story.id == StoryUpdate.story_id)
            .where(
                StoryUpdate.breaking_checked_at.is_(None),
                StoryUpdate.first_entry_at >= since,
                has_articles,
            )
            .order_by(StoryUpdate.first_entry_at.desc(), StoryUpdate.id)
            .limit(limit)
        )
    ).all()
    if not rows:
        return []

    story_ids = {row.story_id for row in rows}
    # Every update of those stories, with its articles' titles newest first:
    # the candidates' own titles and the earlier updates' names both come
    # from here.
    story_rows = (
        await db.execute(
            select(
                StoryUpdate.id,
                StoryUpdate.story_id,
                StoryUpdate.headline,
                StoryUpdate.first_entry_at,
                NewsEntryModel.title,
            )
            .join(NewsEntryModel, NewsEntryModel.story_update_id == StoryUpdate.id)
            .where(StoryUpdate.story_id.in_(story_ids))
            .order_by(NewsEntryModel.date.desc(), NewsEntryModel.id)
        )
    ).all()
    titles: dict[str, list[str]] = defaultdict(list)
    updates_by_story: dict[str, dict[str, tuple[datetime, str]]] = defaultdict(dict)
    for update_id, story_id, headline, first_entry_at, title in story_rows:
        if title not in titles[update_id]:
            titles[update_id].append(title)
        # The first row seen per update is its newest article.
        updates_by_story[story_id].setdefault(
            update_id, (first_entry_at, headline or title)
        )

    candidates = []
    for update_id, story_id, headline, first_entry_at, story_title in rows:
        earlier = sorted(
            (
                (started, name)
                for other_id, (started, name) in updates_by_story[story_id].items()
                if other_id != update_id and started < first_entry_at
            ),
            reverse=True,
        )
        candidates.append(
            BreakingCandidateItem(
                id=update_id,
                story_title=story_title,
                headline=headline,
                article_titles=titles[update_id][:TITLES_PER_UPDATE],
                earlier_headlines=[name for _, name in earlier[:EARLIER_HEADLINES]],
            )
        )
    return candidates


async def update_breaking_verdicts(
    verdicts: dict[str, bool], checked_at: datetime, db: AsyncSession
) -> None:
    """Stores each update's verdict and when it was judged. Commits."""
    for is_breaking in (True, False):
        ids = [update_id for update_id, flag in verdicts.items() if flag is is_breaking]
        if ids:
            await db.execute(
                update(StoryUpdate)
                .where(StoryUpdate.id.in_(ids))
                .values(is_breaking=is_breaking, breaking_checked_at=checked_at)
            )
    await db.commit()


async def select_actively_breaking_update_ids(
    update_ids: list[str], now: datetime, db: AsyncSession
) -> set[str]:
    """Which of `update_ids` are actively breaking at `now`."""
    if not update_ids:
        return set()
    rows = await db.execute(
        select(StoryUpdate.id).where(
            StoryUpdate.id.in_(update_ids), build_actively_breaking_condition(now)
        )
    )
    return set(rows.scalars().all())
