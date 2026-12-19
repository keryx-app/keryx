"""A story's landing page (KER-229): `GET /stories/{id}`.

- The page shows the whole story whatever the reader has muted or filtered:
  it's a direct view, not a ranked one.
- Title: the story's title, else its oldest update's headline, else that
  update's newest article title.
- TLDR (KER-285): the story overview's 2-3 sentences on where the story
  stands (KER-282), shown under the header; `None` for stories with fewer
  than three updates.
- Header (KER-230): one chip per distinct topic across the updates, oldest
  update's first; the `subject` regions across all articles, most articles
  first, then by name, at most MAX_REGION_CHIPS; the number of distinct
  publishers; and when the newest article came out.
- Updates run oldest first. Each shows its headline (else its newest
  article's title), its summary, and its articles, newest first, with the
  reader's bookmark state.
- Summaries are written lazily: an update without one is
  `summary_pending` while `api.domains.stories.rules.text_rules.needs_story_text`
  says it needs text, and the request asks `generate-story-texts` for
  those updates (one event, best effort, de-duplicated per hour by its
  key). A failed attempt shows no spinner until it may retry.
- `bookmarked`: whether the reader saved the story (KER-241), read live.
- Each update's `is_breaking` (KER-264): breaking news under 24 hours old,
  for a reader with Include breaking news on.
- A story that doesn't exist (never did, or was merged into another) is
  not found.
"""

import logging
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.articles import select_subject_regions
from api.domains.stories.crud.bookmarks import select_story_bookmark
from api.domains.stories.crud.views import select_story_page
from api.domains.stories.rules.text_rules import needs_story_text
from api.domains.stories.service.breaking import actively_breaking_update_ids
from api.domains.stories.service.texts import story_texts_event
from api.domains.stories.types import RegionChipRow, StoryPageItem, StoryTextRow
from api.domains.users.service.feed_settings import get_feed_settings
from api.platform.inngest_client import get_inngest_client

logger = logging.getLogger(__name__)

MAX_REGION_CHIPS = 3


class StoryPageChip(BaseModel):
    id: str
    name: str


class StoryPageArticle(BaseModel):
    id: str
    title: str
    url: str
    date: datetime
    publisher: str
    is_paywalled: bool
    bookmarked: bool


class StoryPageUpdate(BaseModel):
    id: str
    headline: str
    summary: str | None
    summary_pending: bool
    first_entry_at: datetime
    latest_entry_at: datetime
    articles: list[StoryPageArticle]
    is_breaking: bool = False


class StoryPage(BaseModel):
    id: str
    title: str | None
    tldr: str | None = None
    update_count: int
    publisher_count: int
    latest_entry_at: datetime | None
    tags: list[StoryPageChip]
    regions: list[StoryPageChip]
    updates: list[StoryPageUpdate]
    bookmarked: bool = False


def _text(update) -> StoryTextRow:
    return StoryTextRow(
        item_id=update.id,
        headline=update.headline,
        summary=update.summary,
        generated_at=update.summary_generated_at,
        failed_at=update.summary_failed_at,
    )


def region_chips(
    entry_ids: list[str],
    subject_regions: dict[str, list[RegionChipRow]],
    limit: int | None = MAX_REGION_CHIPS,
) -> list[StoryPageChip]:
    """The subject regions of `entry_ids`, most articles first, then by
    name; at most `limit` (`None` for all)."""
    counts: Counter[str] = Counter()
    names: dict[str, str] = {}
    for entry_id in entry_ids:
        for region in subject_regions.get(entry_id, []):
            counts[region.id] += 1
            names[region.id] = region.name
    ranked = sorted(
        counts, key=lambda region_id: (-counts[region_id], names[region_id])
    )
    return [
        StoryPageChip(id=region_id, name=names[region_id])
        for region_id in ranked[:limit]
    ]


def assemble_story_page(
    page: StoryPageItem,
    bookmarked: set[str],
    now: datetime,
    subject_regions: dict[str, list[RegionChipRow]] | None = None,
    story_bookmarked: bool = False,
    breaking_update_ids: set[str] | None = None,
) -> tuple[StoryPage, list[str]]:
    """The page, plus the ids of the updates whose summary should be
    requested. See the module docstring."""
    updates = []
    pending = []
    for update in page.updates:
        needs_text = needs_story_text(_text(update), now)
        if needs_text:
            pending.append(update.id)
        updates.append(
            StoryPageUpdate(
                id=update.id,
                headline=update.headline or update.articles[0].title,
                summary=update.summary,
                summary_pending=needs_text,
                first_entry_at=update.first_entry_at,
                latest_entry_at=update.latest_entry_at,
                articles=[
                    StoryPageArticle(
                        **article.model_dump(), bookmarked=article.id in bookmarked
                    )
                    for article in update.articles
                ],
                is_breaking=update.id in (breaking_update_ids or set()),
            )
        )
    title = page.title or (updates[0].headline if updates else None)
    articles = [a for update in page.updates for a in update.articles]
    tags: dict[str, StoryPageChip] = {}
    for update in page.updates:
        tags.setdefault(
            update.tag_id, StoryPageChip(id=update.tag_id, name=update.tag_title)
        )
    return (
        StoryPage(
            id=page.id,
            title=title,
            tldr=page.tldr,
            update_count=len(updates),
            publisher_count=len({a.publisher for a in articles}),
            latest_entry_at=max((a.date for a in articles), default=None),
            tags=list(tags.values()),
            regions=region_chips([a.id for a in articles], subject_regions or {}),
            updates=updates,
            bookmarked=story_bookmarked,
        ),
        pending,
    )


async def _request_summaries(update_ids: list[str], now: datetime) -> None:
    try:
        await get_inngest_client().send(story_texts_event(update_ids, now))
    except Exception:
        logger.exception("Failed to request %d story summaries", len(update_ids))


BookmarkedEntryIds = Callable[[uuid.UUID, list[str], AsyncSession], Awaitable[set[str]]]
"""Which of these entries the reader bookmarked. News bookmarks belong to
engagement, which stories can't import, so the caller passes this in."""


async def get_story_page(
    story_id: str,
    user_id: uuid.UUID,
    db: AsyncSession,
    *,
    bookmarked_entry_ids: BookmarkedEntryIds,
    now: datetime | None = None,
) -> StoryPage | None:
    """See the module docstring. `None` when there's no such story."""
    now = now or datetime.now(UTC)
    page = await select_story_page(story_id, db)
    if page is None:
        return None

    entry_ids = [a.id for update in page.updates for a in update.articles]
    bookmarked = await bookmarked_entry_ids(user_id, entry_ids, db)
    regions = await select_subject_regions(entry_ids, db)
    saved = await select_story_bookmark(user_id, story_id, db) is not None
    breaking = (
        await actively_breaking_update_ids([u.id for u in page.updates], now, db)
        if (await get_feed_settings(user_id, db)).include_breaking_news
        else set()
    )
    story, pending = assemble_story_page(
        page, bookmarked, now, regions, saved, breaking
    )
    if pending:
        await _request_summaries(pending, now)
    return story
