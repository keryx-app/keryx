"""Business logic for the news summary digest: window sizing, topic
candidate ranking, generation orchestration, and staleness detection.
"""

import enum
import logging
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import inngest
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import NewsEntryItem, select_news_entries_by_ids
from api.crud.summaries import (
    SummaryCandidateItem,
    SummaryItem,
    count_new_candidate_groups,
    count_new_candidate_standalone_entries,
    insert_summary,
    insert_summary_topics,
    lock_summary_generation,
    select_group_candidates,
    select_latest_summary,
    select_pending_summary,
    select_standalone_entry_candidates,
    set_summary_completed,
    set_summary_failed,
)
from api.crud.tags import select_tag_by_id
from api.crud.users import (
    select_muted_tag_ids,
    select_user_by_id,
    update_user_last_seen_at,
)
from api.inngest.client import get_inngest_client
from api.services.summary_quota import SummaryQuotaExceededError, get_summary_quota
from api.settings import get_anthropic_settings
from infrastructure.models.summary import SummaryStatus

logger = logging.getLogger(__name__)

_MAX_SUMMARY_TOPICS = 6
"""Upper bound on how many topic paragraphs a single summary can contain --
see this constant's rationale in the design doc's "Topic selection"
section."""

_STALE_NEW_CONTENT_THRESHOLD = 3
"""How many newly-qualifying stories (published after the summary's
window_end) it takes before the summary is considered stale for having
missed real news, rather than just being old."""

_STALE_AGE = timedelta(hours=6)
"""Backstop staleness age: past this, a summary no longer reads as "what I
missed" even if nothing new technically qualifies."""

_SEVEN_DAYS = timedelta(days=7)
_TWELVE_HOURS = timedelta(hours=12)


def compute_summary_window(
    last_seen_at: datetime | None, now: datetime
) -> tuple[datetime, datetime]:
    """The [window_start, window_end] a summary should cover.

    `window_end` is always `now`. `window_start` is never later than
    `now - 12h` (so a too-frequent request still gets a reasonable amount
    of content) and never earlier than `now - 7d` (so a lapsed user's
    summary never reaches for month-old news); between those two bounds it
    tracks `last_seen_at` exactly. `last_seen_at=None` (never generated a
    summary before) is treated the same as "further back than 7 days ago".
    """
    seven_days_ago = now - _SEVEN_DAYS
    twelve_hours_ago = now - _TWELVE_HOURS
    floor = max(last_seen_at or seven_days_ago, seven_days_ago)
    return min(twelve_hours_ago, floor), now


def _rank_and_dedupe_candidates(
    candidates: list[SummaryCandidateItem],
) -> list[SummaryCandidateItem]:
    """Ranks by source count descending, then recency descending, keeping
    only the top-ranked candidate per tag -- guarantees at most one topic
    per tag, matching the target one-paragraph-per-tag digest format."""
    ranked = sorted(
        candidates, key=lambda c: (-c.source_count, -c.most_recent_date.timestamp())
    )
    seen_tag_ids: set[str] = set()
    deduped: list[SummaryCandidateItem] = []
    for candidate in ranked:
        if candidate.tag_id in seen_tag_ids:
            continue
        seen_tag_ids.add(candidate.tag_id)
        deduped.append(candidate)
    return deduped[:_MAX_SUMMARY_TOPICS]


async def select_ranked_topic_candidates(
    user_id: uuid.UUID,
    window_start: datetime,
    window_end: datetime,
    db: AsyncSession,
) -> list[SummaryCandidateItem]:
    """The final, ranked, deduped, capped list of topics a summary for
    `user_id` should cover in [window_start, window_end]."""
    muted_tag_ids = await select_muted_tag_ids(user_id, db)
    groups = await select_group_candidates(muted_tag_ids, window_start, window_end, db)
    standalone = await select_standalone_entry_candidates(
        muted_tag_ids, window_start, window_end, db
    )
    return _rank_and_dedupe_candidates(groups + standalone)


async def trigger_summary_generation(
    user_id: uuid.UUID, db: AsyncSession
) -> SummaryItem:
    """Starts generating a summary for `user_id`, or returns the existing
    one if generation is already in flight -- covers both "Generate" and
    "Regenerate" in the UI, which are the same action from here.

    Returning an in-flight summary is free. Starting a new one needs quota
    left on the user's plan (api.services.summary_quota), else raises
    `SummaryQuotaExceededError`. The per-user lock, held until
    `insert_summary` commits, keeps two concurrent requests from both
    passing the pending and quota checks.

    Reads `User.last_seen_at` *before* overwriting it with `now` -- the
    window formula needs the value from the user's previous summary
    request, and writing first would make every request collapse to the
    12h floor.
    """
    await lock_summary_generation(user_id, db)

    existing_pending = await select_pending_summary(user_id, db)
    if existing_pending is not None:
        return existing_pending

    quota = await get_summary_quota(user_id, db)
    if not quota.can_generate:
        raise SummaryQuotaExceededError(quota)

    user = await select_user_by_id(user_id, db)
    now = datetime.now(UTC)
    window_start, window_end = compute_summary_window(
        user.last_seen_at if user is not None else None, now
    )

    candidates = await select_ranked_topic_candidates(
        user_id, window_start, window_end, db
    )

    summary = await insert_summary(user_id, window_start, window_end, db)
    await update_user_last_seen_at(user_id, now, db)

    try:
        await get_inngest_client().send(
            inngest.Event(
                name="summary/requested",
                data={
                    "summary_id": summary.id,
                    "user_id": str(user_id),
                    "topics": [
                        {"tag_id": candidate.tag_id, "entry_ids": candidate.entry_ids}
                        for candidate in candidates
                    ],
                },
            )
        )
    except Exception:
        logger.exception(
            "Failed to send summary/requested event for summary %s; it will "
            "remain pending",
            summary.id,
        )

    return summary


class StaleReason(enum.StrEnum):
    """Why a completed summary no longer accurately reflects "since your
    last visit". Computed fresh on every GET /summaries/latest call, never
    persisted."""

    NEW_CONTENT = "new_content"
    AGE = "age"
    PREFERENCES_CHANGED = "preferences_changed"


def _is_stale_from_age(completed_at: datetime, now: datetime) -> bool:
    return now - completed_at > _STALE_AGE


def _is_stale_from_preferences(
    preferences_updated_at: datetime | None, created_at: datetime
) -> bool:
    return preferences_updated_at is not None and preferences_updated_at > created_at


async def get_latest_summary_with_staleness(
    user_id: uuid.UUID, db: AsyncSession
) -> tuple[SummaryItem | None, list[StaleReason]]:
    summary = await select_latest_summary(user_id, db)
    if summary is None or summary.status != SummaryStatus.COMPLETED:
        return summary, []

    reasons: list[StaleReason] = []
    muted_tag_ids = await select_muted_tag_ids(user_id, db)
    new_groups = await count_new_candidate_groups(muted_tag_ids, summary.window_end, db)
    new_standalone = await count_new_candidate_standalone_entries(
        muted_tag_ids, summary.window_end, db
    )
    if new_groups + new_standalone >= _STALE_NEW_CONTENT_THRESHOLD:
        reasons.append(StaleReason.NEW_CONTENT)
    if summary.completed_at is not None and _is_stale_from_age(
        summary.completed_at, datetime.now(UTC)
    ):
        reasons.append(StaleReason.AGE)
    user = await select_user_by_id(user_id, db)
    if user is not None and _is_stale_from_preferences(
        user.preferences_updated_at, summary.created_at
    ):
        reasons.append(StaleReason.PREFERENCES_CHANGED)

    return summary, reasons


_MODEL_NAME = "claude-sonnet-4-5"

_CONTENT_TRUNCATION_CHARS = 1500
"""Cap on how much of each article's extracted content is included in the
generation prompt -- same rationale and value as
api.services.tagging._CONTENT_TRUNCATION_CHARS."""

_SYSTEM_PROMPT = (
    "You are a news digest writer. You will be given a numbered list of "
    "topics, each with a tag name and one or more article titles (and, when "
    "available, an excerpt of the article's body text). Write one short, "
    "neutral news-digest paragraph per topic -- 1 to 3 sentences -- "
    "summarizing what happened, in the style of a wire-service brief. Do "
    "not mention the number of sources or the tag name in the paragraph "
    "text itself; both are shown separately in the UI. Write for a reader "
    "who has not seen these articles yet."
)


class TopicSummary(BaseModel):
    index: int
    text: str


class SummaryGenerationResult(BaseModel):
    topics: list[TopicSummary]


@lru_cache
def _get_agent() -> Agent:
    settings = get_anthropic_settings()
    model = AnthropicModel(
        _MODEL_NAME, provider=AnthropicProvider(api_key=settings.anthropic_api_key)
    )
    return Agent(model=model, system_prompt=_SYSTEM_PROMPT)


def _format_topic_line(index: int, tag_title: str, entries: list[NewsEntryItem]) -> str:
    lines = [f"{index}. Tag: {tag_title}"]
    for entry in entries:
        line = f"- {entry.title}"
        if entry.content:
            line = f"{line}\n  {entry.content[:_CONTENT_TRUNCATION_CHARS]}"
        lines.append(line)
    return "\n".join(lines)


def _build_generation_prompt(topics: list[tuple[str, list[NewsEntryItem]]]) -> str:
    return "\n\n".join(
        _format_topic_line(index, tag_title, entries)
        for index, (tag_title, entries) in enumerate(topics)
    )


async def generate_topic_paragraphs(
    topics: list[tuple[str, list[NewsEntryItem]]],
) -> SummaryGenerationResult:
    """Calls Claude once to write every topic's paragraph in a single
    request, so topics read as one cohesive digest rather than independently
    generated snippets. Kept separate from `generate_summary_content` so
    that function's unit tests can mock this one rather than the LLM call
    itself, matching api.services.tagging.classify_titles."""
    prompt = _build_generation_prompt(topics)
    agent_result = await _get_agent().run(prompt, output_type=SummaryGenerationResult)
    return SummaryGenerationResult(
        topics=[topic.model_dump() for topic in agent_result.output.topics]
    )


async def generate_summary_content(
    summary_id: str, topics_payload: list[dict], db: AsyncSession
) -> None:
    """Resolves each topic's tag + articles, calls the LLM for the
    paragraphs, and persists the result -- or marks the summary FAILED on
    any exception. Called from the `generate_summary` Inngest function
    (api.inngest.functions)."""
    try:
        resolved: list[tuple[str, str, list[NewsEntryItem]]] = []
        for topic in topics_payload:
            entries = await select_news_entries_by_ids(topic["entry_ids"], db)
            tag = await select_tag_by_id(topic["tag_id"], db)
            if tag is None or not entries:
                continue
            resolved.append((tag.id, tag.title, entries))

        if resolved:
            result = await generate_topic_paragraphs(
                [(tag_title, entries) for _tag_id, tag_title, entries in resolved]
            )
            text_by_index = {topic.index: topic.text for topic in result.topics}
            topic_rows = [
                {
                    "position": position,
                    "tag_id": tag_id,
                    "text": text_by_index[position],
                    "entry_ids": [entry.id for entry in entries],
                }
                for position, (tag_id, _tag_title, entries) in enumerate(resolved)
                if position in text_by_index
            ]
            if topic_rows:
                await insert_summary_topics(summary_id, topic_rows, db)

        await set_summary_completed(summary_id, _MODEL_NAME, db)
    except Exception as exc:
        logger.exception("Summary generation failed for summary %s", summary_id)
        await set_summary_failed(summary_id, str(exc), db)
