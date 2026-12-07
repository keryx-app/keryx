"""The story overview: a TLDR for stories with three or more updates (KER-282).

The title stays neutral on purpose, so it never says where a long story
stands. One Claude Haiku 5.5 call per story writes a TLDR of 2-3 sentences:
one sentence of background, then where things stand now. It reads the story
title and the update headlines (update summaries are written lazily and may
not exist yet).

It runs eagerly, at ingest: `write-story-overviews-N` in
`process_ingested_entries`, after the update split and before the breaking
news check, for the stories the run's articles are in, and a final step of
`resplit-recent-stories` for the stories it re-split. Which stories need one
(`needs_overview`) and how the prompt is built live in
`api.domains.stories.rules.overview_rules`.

A story with two updates needs an overview but gets no TLDR yet: its count
is recorded without a call. KER-283 adds the title check to the same call.
A failed call stores nothing, so the story still needs an overview and the
next run that touches it tries again. When the TLDR changes,
`story.updated` is published on the story's channel.
"""

import logging
from functools import lru_cache

from pydantic_ai import Agent
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.overview import (
    select_overview_context,
    select_overview_states,
    select_story_ids_of_entries,
    update_story_overview,
)
from api.domains.stories.rules.overview_rules import (
    StoryOverview,
    build_overview_prompt,
    needs_overview,
    needs_tldr,
)
from api.domains.stories.service.texts import STORY_UPDATED
from api.platform.llm import HAIKU_MODEL, build_agent
from api.platform.pubsub import publish_story_event

logger = logging.getLogger(__name__)

_MODEL_NAME = HAIKU_MODEL

_SYSTEM_PROMPT = (
    "You write the TLDR of a developing news story: what a reader needs to "
    "know to catch up. You get the story's title and the headlines of its "
    "updates, oldest first, each with the date it was first reported.\n"
    "Write 2 to 3 sentences. The first gives the background: what the story "
    "is about and how it started. The rest say where things stand now, "
    "drawing on the latest updates. Don't just repeat the latest headline.\n"
    "Use only facts the headlines state. Write neutrally, in the style of a "
    "wire-service brief. Don't use relative dates such as 'yesterday', "
    "'this week' or 'recently', since the text is read days later; give a "
    "date only when it matters. Don't mention updates, headlines or sources."
)


@lru_cache
def _get_agent() -> Agent:
    return build_agent(_MODEL_NAME, _SYSTEM_PROMPT, effort="low")


async def generate_story_overview(prompt: str) -> StoryOverview:
    """One Claude call. Kept apart so tests can mock it instead of the LLM."""
    result = await _get_agent().run(prompt, output_type=StoryOverview)
    return result.output


async def stories_needing_overview(story_ids: list[str], db: AsyncSession) -> list[str]:
    """The stories among `story_ids` that `needs_overview`, sorted."""
    states = await select_overview_states(story_ids, db)
    return [
        state.story_id
        for state in states
        if needs_overview(state.update_count, state.overview_update_count)
    ]


async def find_stories_needing_overview(
    entry_ids: list[str], db: AsyncSession
) -> list[str]:
    """The stories the run's articles are in that `needs_overview`."""
    story_ids = await select_story_ids_of_entries(entry_ids, db)
    return await stories_needing_overview(story_ids, db)


async def write_story_overview(story_id: str, db: AsyncSession) -> bool:
    """Writes the story's overview if it still needs one. Returns whether
    its TLDR changed. Raises when the call fails, storing nothing."""
    context = await select_overview_context(story_id, db)
    if context is None:
        return False
    update_count = len(context.updates)
    if not needs_overview(update_count, context.overview_update_count):
        return False

    tldr: str | None = None
    if needs_tldr(update_count):
        overview = await generate_story_overview(build_overview_prompt(context))
        tldr = overview.tldr

    await update_story_overview(story_id, tldr, update_count, db)
    changed = tldr != context.tldr
    if changed:
        await publish_story_event(story_id, STORY_UPDATED, {"update_ids": []})
    logger.info(
        "Story overview for %s at %d updates%s",
        story_id,
        update_count,
        ", TLDR changed" if changed else "",
    )
    return changed
