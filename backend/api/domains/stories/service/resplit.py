"""One-off backfill that re-splits recent stories into updates (KER-223).

Stories formed before KER-222 hold all their articles in one update. For
every story active in the last `RESPLIT_WINDOW_DAYS` days that still has a
single update with two or more articles, `resplit_story` replays the update
assignment (`api.domains.stories.service.updates.assign_story_updates`) over its
articles in date order:

- The articles of the story's first UTC day stay in the original update, so
  it keeps its id (feed rows, Top stories candidates and reader events
  still point at it).
- Each later day is one assignment call, split into batches of at most
  `MAX_ARTICLES_PER_CALL`. Articles of later days are hidden from the call,
  so it only sees what had happened by then.
- When the replay created updates, the original update's headline, written
  from every article before, is rewritten from the articles it kept.

Stories that already have two or more updates are skipped, so running it
again leaves split stories alone; stories that stayed a single update are
checked again.
"""

import logging
from datetime import datetime, timedelta
from itertools import groupby

from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.assignment import (
    select_stories_to_resplit,
    select_story_entry_dates,
    select_story_update_article_titles,
)
from api.domains.stories.crud.grouping import select_latest_story_update
from api.domains.stories.crud.updates import update_story_update_headline
from api.domains.stories.service.grouping import generate_group_title
from api.domains.stories.service.updates import assign_story_updates
from api.domains.stories.types import StoryEntryDateItem

logger = logging.getLogger(__name__)

RESPLIT_WINDOW_DAYS = 30
MAX_ARTICLES_PER_CALL = 15

RESPLIT_EVENT = "stories/resplit.requested"
"""Starts `resplit-recent-stories`. There's no endpoint for it: send it (with
`{}` as data), or invoke the function, from the Inngest dashboard."""


async def find_stories_to_resplit(now: datetime, db: AsyncSession) -> list[str]:
    since = now - timedelta(days=RESPLIT_WINDOW_DAYS)
    return await select_stories_to_resplit(since, db)


def replay_batches(entries: list[StoryEntryDateItem]) -> list[list[str]]:
    """The assignment batches for a story's articles (oldest first): one per
    UTC day after the first, each capped at `MAX_ARTICLES_PER_CALL`. The
    first day's articles are the seed and get no batch."""
    days = [
        [entry.id for entry in day]
        for _, day in groupby(entries, key=lambda entry: entry.date.date())
    ]
    return [
        day[start : start + MAX_ARTICLES_PER_CALL]
        for day in days[1:]
        for start in range(0, len(day), MAX_ARTICLES_PER_CALL)
    ]


async def resplit_story(story_id: str, db: AsyncSession) -> int:
    """Replays the update assignment over one story. Returns how many
    updates it created."""
    original = await select_latest_story_update(story_id, db)
    batches = replay_batches(await select_story_entry_dates(story_id, db))

    created = 0
    for index, batch in enumerate(batches):
        later = [entry_id for rest in batches[index + 1 :] for entry_id in rest]
        plan = await assign_story_updates(story_id, batch, db, ignore_entry_ids=later)
        created += len(plan.creates)

    if created:
        titles = await select_story_update_article_titles(original.id, db)
        if len(titles) > 1:
            headline = await generate_group_title(titles)
            await update_story_update_headline(original.id, headline, db)
        elif titles:
            await update_story_update_headline(original.id, titles[0], db)
    return created
