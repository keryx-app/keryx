"""A story's landing page (KER-229): `GET /stories/{id}`.

- The page shows the whole story whatever the reader has muted or filtered:
  it's a direct view, not a ranked one.
- Title: the story's title, else its oldest update's headline, else that
  update's newest article title.
- Updates run oldest first. Each shows its headline (else its newest
  article's title), its summary, and its articles, newest first, with the
  reader's bookmark state.
- Summaries are written lazily: an update without one is
  `summary_pending` while `api.services.story_text_rules.needs_story_text`
  says it needs text, and the request asks `generate-story-texts` for
  those updates (one event, best effort, de-duplicated per hour by its
  key). A failed attempt shows no spinner until it may retry.
- A story merged into another, or emptied because its articles moved, is
  answered with `merged_into` (following chains) and no updates. A story
  that never existed, or was deleted with its tag, is not found.
"""

import logging
import uuid
from datetime import UTC, datetime

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.bookmarks import select_bookmarked_entry_ids_for_entries
from api.crud.stories import (
    StoryPageItem,
    select_story_page,
    select_story_redirect,
)
from api.crud.story_texts import StoryTextRow
from api.inngest.client import get_inngest_client
from api.services.story_text_rules import needs_story_text
from api.services.story_texts import story_texts_event

logger = logging.getLogger(__name__)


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


class StoryPage(BaseModel):
    id: str
    title: str | None
    update_count: int
    updates: list[StoryPageUpdate]
    merged_into: str | None = None


def _text(update) -> StoryTextRow:
    return StoryTextRow(
        item_id=update.id,
        headline=update.headline,
        summary=update.summary,
        generated_at=update.summary_generated_at,
        failed_at=update.summary_failed_at,
    )


def assemble_story_page(
    page: StoryPageItem, bookmarked: set[str], now: datetime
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
            )
        )
    title = page.title or (updates[0].headline if updates else None)
    return (
        StoryPage(id=page.id, title=title, update_count=len(updates), updates=updates),
        pending,
    )


async def _request_summaries(update_ids: list[str], now: datetime) -> None:
    try:
        await get_inngest_client().send(story_texts_event(update_ids, now))
    except Exception:
        logger.exception("Failed to request %d story summaries", len(update_ids))


async def get_story_page(
    story_id: str,
    user_id: uuid.UUID,
    db: AsyncSession,
    now: datetime | None = None,
) -> StoryPage | None:
    """See the module docstring. `None` when there's no such story."""
    now = now or datetime.now(UTC)
    page = await select_story_page(story_id, db)
    if page is None:
        target = await select_story_redirect(story_id, db)
        if target is None:
            return None
        return StoryPage(
            id=story_id, title=None, update_count=0, updates=[], merged_into=target
        )

    entry_ids = [a.id for update in page.updates for a in update.articles]
    bookmarked = await select_bookmarked_entry_ids_for_entries(user_id, entry_ids, db)
    story, pending = assemble_story_page(page, bookmarked, now)
    if pending:
        await _request_summaries(pending, now)
    return story
