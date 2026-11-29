"""Splits stories into updates by development (KER-222).

Runs after story matching in `process_ingested_entries`: for each story that
got new articles in the run and also holds earlier ones, one
`claude-haiku-4-5` call decides which new articles cover an existing update
and which report a new development, and writes headlines for the new updates
and, once a story has two updates, a stable title for the whole story. The
rules for reading the answer live in `api.domains.stories.rules.update_rules`.

A failed call leaves the articles in the update story matching put them in.
"""

import logging
from collections.abc import Iterable
from functools import lru_cache

from pydantic_ai import Agent
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.assignment import (
    select_stories_to_assign,
    select_story_assignment_context,
)
from api.domains.stories.crud.updates import (
    add_entries_to_story_update,
    insert_update_into_story,
    update_story_title,
)
from api.domains.stories.rules.update_rules import (
    AssignmentPlan,
    StoryUpdateDecision,
    build_assignment_prompt,
    plan_assignment,
)
from api.platform.settings import get_anthropic_settings

logger = logging.getLogger(__name__)

_MODEL_NAME = "claude-haiku-4-5"

_SYSTEM_PROMPT = (
    "You maintain the timeline of a developing news story. A story is made of "
    "updates; each update is one development: an event, a decision, an "
    "announcement, a reaction or a reversal. You get the story's existing "
    "updates and some new articles that belong to the story.\n"
    "For every new article, set `update` to the label of the existing update "
    "it covers (for example `U2`) when it reports the same development, even "
    "from a new angle or with more detail. Set it to a new key (`N1`, `N2`, "
    "...) when it reports a new development, and give articles about the same "
    "new development the same key. Prefer an existing update unless the "
    "article clearly reports something that happened after it, or a "
    "different event.\n"
    "For each new key, write a neutral headline of 12 words or fewer that "
    "states the development. Don't use quotation marks.\n"
    "When asked for a story title, write a neutral title of 8 words or fewer "
    "for the whole story that stays true as it develops: name who and what, "
    "not the latest outcome (for example 'Jensen Huang scandal at Nvidia', not "
    "'Huang resigns')."
)


@lru_cache
def _get_agent() -> Agent:
    settings = get_anthropic_settings()
    model = AnthropicModel(
        _MODEL_NAME, provider=AnthropicProvider(api_key=settings.anthropic_api_key)
    )
    return Agent(model=model, system_prompt=_SYSTEM_PROMPT)


async def decide_story_updates(prompt: str) -> StoryUpdateDecision:
    """One Claude call. Kept apart so tests can mock it instead of the LLM."""
    result = await _get_agent().run(prompt, output_type=StoryUpdateDecision)
    return result.output


async def find_stories_to_assign(
    entry_ids: list[str], db: AsyncSession
) -> dict[str, list[str]]:
    """The stories the run's articles joined that also hold earlier
    articles, with the run's articles in each."""
    return await select_stories_to_assign(entry_ids, db)


async def assign_story_updates(
    story_id: str,
    new_entry_ids: list[str],
    db: AsyncSession,
    ignore_entry_ids: Iterable[str] = (),
) -> AssignmentPlan:
    """Asks Claude where `new_entry_ids` belong in `story_id` and applies the
    answer. Articles in `ignore_entry_ids` are hidden from the call, which
    the re-split backfill uses for articles it hasn't replayed yet. Returns
    the plan it applied (empty when there was nothing to decide)."""
    context = await select_story_assignment_context(
        story_id, new_entry_ids, db, ignore_entry_ids
    )
    if context is None or not context.updates or not context.articles:
        return AssignmentPlan()

    decision = await decide_story_updates(build_assignment_prompt(context))
    plan = plan_assignment(context, decision)

    for update_id, entry_ids in plan.moves.items():
        await add_entries_to_story_update(update_id, entry_ids, db)
    for created in plan.creates:
        await insert_update_into_story(
            story_id, created.headline, created.tag_id, created.entry_ids, db
        )
    if plan.story_title is not None:
        await update_story_title(story_id, plan.story_title, db)

    logger.info(
        "Assigned %d new articles in story %s: %d moved, %d new updates%s",
        len(context.articles),
        story_id,
        sum(len(ids) for ids in plan.moves.values()),
        len(plan.creates),
        ", titled" if plan.story_title else "",
    )
    return plan
