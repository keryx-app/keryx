"""Generated headlines and summaries for story updates (KER-179, KER-236).

Each update a reader's Top stories show gets a headline of 12 words or
fewer and a 1-2 sentence summary, written once by Claude Haiku and shared by
every reader. The LLM only writes text. It never picks or orders stories.

`write_story_texts` runs inside the `generate-story-texts` Inngest function.
For each story it re-checks `needs_story_text` (another run may have written
it already), builds the prompt from the story's articles (its own and those
merged into it, newest first) and stores the result on the story update
(KER-224): the summary always, the headline only when the update has none.
A failed call is recorded with `summary_failed_at`. It is retried on a later
request after `RETRY_AFTER`.

Requesting (KER-236): `request_story_texts` ranks the given readers' Top
stories for every period, personalized and not
(`api.services.top_stories.find_top_story_update_ids`), keeps the updates
that `needs_story_text`, and sends one `briefing/stories.selected` event.
The ingest stage sends one event for every active reader at once, after the
candidate sets are recomputed. Its `key` (the sorted ids plus the UTC hour)
is the function's idempotency key, so the same set is generated at most
once an hour. A story page asks for its own updates
(`api.services.story_pages`).

Notifying: once texts are written, `notify_story_texts_ready` publishes
`top_stories.updated` with the updated ids on the shared `top-stories:events`
channel (the text and the candidate sets are the same for every reader), and
`story.updated` on each affected story's channel (KER-233).
"""

import asyncio
import hashlib
import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from functools import lru_cache

import inngest
from pydantic import BaseModel, field_validator
from pydantic_ai import Agent
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.briefing_articles import StoryArticleRow, select_story_articles
from api.crud.stories import select_story_ids_of_updates
from api.crud.story_candidates import select_merged_item_ids
from api.crud.story_texts import (
    mark_story_text_failed,
    select_entry_contents,
    select_story_texts,
    upsert_story_text,
)
from api.inngest.client import get_inngest_client
from api.services.pubsub import publish_story_event, publish_top_stories_event
from api.services.story_text_rules import needs_story_text
from api.services.top_stories import find_top_story_update_ids
from api.settings import get_anthropic_settings

logger = logging.getLogger(__name__)

_MODEL_NAME = "claude-haiku-4-5"

_MAX_HEADLINE_WORDS = 12

_MAX_ARTICLES_IN_PROMPT = 8
"""The newest articles of a story that go into its prompt. A big story can
have dozens, and more of them adds cost, not accuracy."""

_CONTENT_TRUNCATION_CHARS = 1500
"""Same cap as api.services.tagging and api.services.summaries."""

_SYSTEM_PROMPT = (
    "You write headlines and summaries for a news briefing. You will be given "
    "the articles that cover one news story, newest first: each with its "
    "publisher and title and, when available, an excerpt of its text. Write a "
    f"neutral headline of at most {_MAX_HEADLINE_WORDS} words and a summary "
    "of 1 to 2 sentences that says what happened, in the style of a "
    "wire-service brief. Use only facts the articles state. Do not name the "
    "publishers. Write for a reader who has not seen these articles."
)


class GeneratedStoryText(BaseModel):
    headline: str
    summary: str

    @field_validator("headline")
    @classmethod
    def _short_headline(cls, value: str) -> str:
        # A ValueError here makes pydantic-ai ask the model to try again.
        value = value.strip()
        if not value:
            raise ValueError("The headline must not be empty")
        if len(value.split()) > _MAX_HEADLINE_WORDS:
            raise ValueError(
                f"The headline must be {_MAX_HEADLINE_WORDS} words or fewer"
            )
        return value

    @field_validator("summary")
    @classmethod
    def _non_empty_summary(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("The summary must not be empty")
        return value


@lru_cache
def _get_agent() -> Agent:
    settings = get_anthropic_settings()
    model = AnthropicModel(
        _MODEL_NAME, provider=AnthropicProvider(api_key=settings.anthropic_api_key)
    )
    return Agent(model=model, system_prompt=_SYSTEM_PROMPT)


def build_story_prompt(
    articles: list[StoryArticleRow], contents: dict[str, str]
) -> str:
    """`articles` must already be newest first."""
    lines = ["Articles about one news story, newest first:"]
    for article in articles[:_MAX_ARTICLES_IN_PROMPT]:
        lines.append(f"- {article.source_name}: {article.title}")
        content = contents.get(article.entry_id)
        if content:
            lines.append(f"  {content[:_CONTENT_TRUNCATION_CHARS]}")
    return "\n".join(lines)


async def generate_story_text(prompt: str) -> GeneratedStoryText:
    """The one LLM call, kept separate so tests can mock it."""
    result = await _get_agent().run(prompt, output_type=GeneratedStoryText)
    return result.output


def _newest_first(articles: list[StoryArticleRow]) -> list[StoryArticleRow]:
    return sorted(articles, key=lambda a: (-a.date.timestamp(), a.entry_id))


async def write_story_texts(
    item_ids: list[str], db: AsyncSession, now: datetime | None = None
) -> list[str]:
    """Writes text for each story in `item_ids` that still needs it, with
    the LLM calls running concurrently. Returns the ids that got new text.
    A failed call marks that story failed and never stops the others."""
    now = now or datetime.now(UTC)
    texts = await select_story_texts(item_ids, db)
    merged = await select_merged_item_ids(item_ids, db)
    story_ids = {item_id: merged.get(item_id, [item_id]) for item_id in item_ids}
    articles = await select_story_articles(
        [story for stories in story_ids.values() for story in stories], db
    )
    by_story: dict[str, list[StoryArticleRow]] = {}
    for article in articles:
        by_story.setdefault(article.item_id, []).append(article)

    jobs: list[tuple[str, list[StoryArticleRow]]] = []
    for item_id, stories in story_ids.items():
        own = _newest_first([a for story in stories for a in by_story.get(story, [])])
        if own and needs_story_text(texts.get(item_id), now):
            jobs.append((item_id, own))
    if not jobs:
        return []

    contents = await select_entry_contents(
        [a.entry_id for _, own in jobs for a in own[:_MAX_ARTICLES_IN_PROMPT]], db
    )
    results = await asyncio.gather(
        *(generate_story_text(build_story_prompt(own, contents)) for _, own in jobs),
        return_exceptions=True,
    )

    ready: list[str] = []
    for (item_id, _), result in zip(jobs, results, strict=True):
        if isinstance(result, BaseException):
            logger.error(
                "Story text generation failed for %s", item_id, exc_info=result
            )
            await mark_story_text_failed(item_id, now, db)
            continue
        await upsert_story_text(item_id, result.headline, result.summary, now, db)
        ready.append(item_id)
    return ready


STORIES_SELECTED_EVENT = "briefing/stories.selected"
TOP_STORIES_UPDATED = "top_stories.updated"
STORY_UPDATED = "story.updated"


def story_texts_event(item_ids: list[str], now: datetime) -> inngest.Event:
    ids = sorted(set(item_ids))
    digest = hashlib.sha256(",".join(ids).encode()).hexdigest()[:32]
    return inngest.Event(
        name=STORIES_SELECTED_EVENT,
        data={"item_ids": ids, "key": f"{digest}-{now:%Y%m%d%H}"},
    )


async def find_story_ids_needing_text(
    user_ids: Sequence[uuid.UUID | str], db: AsyncSession, now: datetime
) -> list[str]:
    update_ids = await find_top_story_update_ids(user_ids, db)
    texts = await select_story_texts(update_ids, db)
    return [
        update_id
        for update_id in update_ids
        if needs_story_text(texts.get(update_id), now)
    ]


async def request_story_texts(
    user_ids: Sequence[uuid.UUID | str], db: AsyncSession, now: datetime | None = None
) -> None:
    """Asks for text for the stories these readers will see. Best effort:
    a failure is logged and rolled back, and the next rebuild asks again."""
    now = now or datetime.now(UTC)
    try:
        item_ids = await find_story_ids_needing_text(user_ids, db, now)
        if item_ids:
            await get_inngest_client().send(story_texts_event(item_ids, now))
    except Exception:
        await db.rollback()
        logger.exception("Failed to request story texts for %d users", len(user_ids))


async def notify_story_texts_ready(item_ids: list[str], db: AsyncSession) -> None:
    """Tells anyone with Top stories open, and anyone with one of these
    updates' story pages open (KER-233), that their text is ready."""
    await publish_top_stories_event(TOP_STORIES_UPDATED, {"update_ids": item_ids})
    stories = await select_story_ids_of_updates(item_ids, db)
    for story_id, update_ids in stories.items():
        await publish_story_event(story_id, STORY_UPDATED, {"update_ids": update_ids})


async def record_story_text(
    item_id: str,
    headline: str,
    summary: str,
    db: AsyncSession,
    now: datetime | None = None,
) -> None:
    """Stores a story's text the way `write_story_texts` does, then tells
    anyone showing it. Only e2e uses this (through `/testing`), to watch a
    pending summary fill in without a real LLM call. Unlike a real run it
    always replaces the headline, so the test can see it change."""
    await upsert_story_text(
        item_id,
        headline,
        summary,
        now or datetime.now(UTC),
        db,
        replace_headline=True,
    )
    await notify_story_texts_ready([item_id], db)
