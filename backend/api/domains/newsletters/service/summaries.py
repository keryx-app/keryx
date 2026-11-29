"""Topic ranking and paragraph generation for the newsletter's summary
(api.domains.newsletters.service.delivery). The on-demand summary that also used them
was
removed in KER-183; its rows stay in the `summaries` table.
"""

import logging
import uuid
from datetime import datetime
from functools import lru_cache

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.news.service.entries import get_news_entries
from api.domains.news.types import NewsEntryItem
from api.domains.newsletters.crud.summaries import (
    insert_summary_topics,
    select_story_update_candidates,
    set_summary_completed,
    set_summary_failed,
)
from api.domains.newsletters.types import SummaryCandidateItem
from api.domains.taxonomy.service.tags import find_tag
from api.domains.users.service.users import muted_tag_ids
from api.platform.settings import get_anthropic_settings

logger = logging.getLogger(__name__)

_MAX_SUMMARY_TOPICS = 6
"""Upper bound on how many topic paragraphs a single summary can contain --
see this constant's rationale in the design doc's "Topic selection"
section."""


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
    muted_tags = await muted_tag_ids(user_id, db)
    candidates = await select_story_update_candidates(
        muted_tags, window_start, window_end, db
    )
    return _rank_and_dedupe_candidates(candidates)


_MODEL_NAME = "claude-sonnet-5"

_CONTENT_TRUNCATION_CHARS = 1500
"""Cap on how much of each article's extracted content is included in the
generation prompt -- same rationale and value as
api.domains.news.service.tagging.classifier._CONTENT_TRUNCATION_CHARS."""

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
    itself, matching api.domains.news.service.tagging.classifier.classify_titles."""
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
    any exception. Called from the newsletter's generate step
    (api.domains.newsletters.service.delivery)."""
    try:
        resolved: list[tuple[str, str, list[NewsEntryItem]]] = []
        for topic in topics_payload:
            entries = await get_news_entries(topic["entry_ids"], db)
            tag = await find_tag(topic["tag_id"], db)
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
