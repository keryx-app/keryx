"""Similarity-based news-story grouping for newly-classified entries.

Called once per entry from the Inngest function in `api.inngest.functions`
(`process_ingested_entries`) -- each entry is retried on its own inside its
step, so a slow embedding call or an unlucky match never affects the rest
of the batch.
"""

import logging
import math
from datetime import timedelta
from functools import lru_cache

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news_groups import (
    add_entries_to_group,
    create_news_group,
    merge_news_groups,
    select_embedding_candidates,
    select_news_entry_grouping_info,
    select_news_group_member_titles,
    select_oldest_group_id,
    set_news_entry_embedding,
    update_news_group_title,
)
from api.crud.stories import (
    sync_story_update_with_group,
    update_story_update_headline,
    upsert_standalone_story_update,
)
from api.services.embeddings import generate_embedding
from api.settings import get_anthropic_settings
from infrastructure.models.news import ClassificationStatus

logger = logging.getLogger(__name__)

_GROUPING_WINDOW_DAYS = 5
"""How far back (by ingested_at) a candidate can be and still be compared
against a newly-classified entry. Bounds both the candidate pool size and
how far a chained group can drift topically over time."""

_SIMILARITY_THRESHOLD = 0.85
"""Cosine similarity floor for two entries to be considered the same story.
Starting value -- tune by observation, same as this codebase's other
empirically-set constants (e.g. tagging.py's _MAX_ENTRIES_PER_CLASSIFICATION_CALL)."""

_EMBEDDING_CONTENT_TRUNCATION_CHARS = 1500
"""Mirrors tagging.py's _CONTENT_TRUNCATION_CHARS -- kept as a separate
constant rather than a shared import so this module's embedding-input
shaping doesn't couple to the tagging module's prompt-building concerns."""

_TITLE_MODEL_NAME = "claude-haiku-4-5"

_TITLE_SYSTEM_PROMPT = (
    "You are a news editor. You will be given the headlines of several "
    "articles from different sources that all cover the same underlying "
    "story. Write a single short, neutral title (under 12 words) that "
    "summarizes the story without favoring any one source's phrasing. Do "
    "not use quotation marks."
)


class GroupTitle(BaseModel):
    title: str


@lru_cache
def _get_title_agent() -> Agent:
    settings = get_anthropic_settings()
    model = AnthropicModel(
        _TITLE_MODEL_NAME,
        provider=AnthropicProvider(api_key=settings.anthropic_api_key),
    )
    return Agent(model=model, system_prompt=_TITLE_SYSTEM_PROMPT)


async def generate_group_title(member_titles: list[str]) -> str:
    """Calls Claude once to synthesize a short neutral title summarizing
    every current member's headline. Kept separate from `group_news_entry`
    so that function's unit tests can mock this one rather than the LLM
    call itself."""
    prompt = "Headlines:\n" + "\n".join(f"- {title}" for title in member_titles)
    agent_result = await _get_title_agent().run(prompt, output_type=GroupTitle)
    return agent_result.output.title


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _embedding_text(title: str, content: str | None) -> str:
    if content:
        return f"{title}\n{content[:_EMBEDDING_CONTENT_TRUNCATION_CHARS]}"
    return title


async def group_news_entry(entry_id: str, db: AsyncSession) -> None:
    """Embeds `entry_id` (if it's CLASSIFIED) and applies the join/merge
    decision against same-tag/recent-window candidates:

    - No match above `_SIMILARITY_THRESHOLD` -> stays ungrouped.
    - Matches only bare (ungrouped) entries -> a new group is created.
    - Matches touch exactly one existing group -> joins it.
    - Matches touch 2+ existing groups -> they're merged into the oldest,
      which this entry then joins.

    Whenever group membership changes, the group's title is regenerated
    from every current member's headline.

    Each decision is mirrored into stories and updates (KER-217): the entry
    first becomes a one-update story of its own, before the embedding call
    can fail, and a group it joins or forms is then synced into a story with
    the group's id, which absorbs the members' previous updates.
    """
    info = await select_news_entry_grouping_info(entry_id, db)
    if info is None:
        return
    if info.classification_status != ClassificationStatus.CLASSIFIED:
        return
    if info.tag_id is None:
        return

    await upsert_standalone_story_update(entry_id, info.tag_id, db)

    embedding = await generate_embedding(_embedding_text(info.title, info.content))
    await set_news_entry_embedding(entry_id, embedding, db)

    since = info.ingested_at - timedelta(days=_GROUPING_WINDOW_DAYS)
    candidates = await select_embedding_candidates(info.tag_id, entry_id, since, db)

    matches = [
        candidate
        for candidate in candidates
        if _cosine_similarity(embedding, candidate.embedding) >= _SIMILARITY_THRESHOLD
    ]
    if not matches:
        return

    matched_group_ids = {c.group_id for c in matches if c.group_id is not None}
    matched_bare_ids = [c.id for c in matches if c.group_id is None]

    if not matched_group_ids:
        target_group_id = await create_news_group(
            info.title, info.tag_id, [entry_id, *matched_bare_ids], db
        )
    else:
        target_group_id = await select_oldest_group_id(list(matched_group_ids), db)
        absorbed_ids = [gid for gid in matched_group_ids if gid != target_group_id]
        if absorbed_ids:
            await merge_news_groups(target_group_id, absorbed_ids, db)
        await add_entries_to_group(target_group_id, [entry_id, *matched_bare_ids], db)
    await sync_story_update_with_group(target_group_id, db)

    member_titles = await select_news_group_member_titles(target_group_id, db)
    new_title = await generate_group_title(member_titles)
    await update_news_group_title(target_group_id, new_title, db)
    await update_story_update_headline(target_group_id, new_title, db)
