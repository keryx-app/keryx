"""The story overview: a TLDR for stories with three or more updates
(KER-282), and a check that the story title still fits (KER-283).

The title stays neutral on purpose, so it never says where a long story
stands. One Claude Haiku 5.5 call per story writes a TLDR of 2-3 sentences:
one sentence of background, then where things stand now. It reads the story
title and the update headlines (update summaries are written lazily and may
not exist yet).

The same call checks whether the title still fits the whole story. Titles
should change rarely, since readers recognise a story by its title in Saved
stories, the Briefing and shared links: the model must give a reason
(`subject_changed`, `scope_changed`, `misleading`), a near-duplicate is
dropped, and a title written in the last 24 hours isn't checked at all. The
rules live in `api.domains.stories.rules.overview_rules`. Every change is
logged with the old title, the new one and the reason.

It runs eagerly, at ingest: `write-story-overviews-N` in
`process_ingested_entries`, after the update split and before the breaking
news check (whose prompt shows the title), for the stories the run's
articles are in, and a final step of `resplit-recent-stories` for the
stories it re-split.

The call is asked only for what the story needs: a TLDR from three updates,
a title check when the title is out of its cooldown. When it needs neither
(two updates with a fresh title), its count is recorded without a call. A
failed call stores nothing, so the story still needs an overview and the
next run that touches it tries again. When the TLDR or the title changes,
`story.updated` is published on the story's channel, and once the step is
done `notify_overviews_changed` publishes one `top_stories.updated` for all
the stories that changed, so open Top stories refetch (KER-286).
"""

import logging
from datetime import UTC, datetime
from functools import lru_cache

from pydantic import BaseModel
from pydantic_ai import Agent
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.overview import (
    select_active_story_ids,
    select_overview_context,
    select_overview_states,
    select_story_ids_of_entries,
    update_story_overview,
)
from api.domains.stories.rules.overview_rules import (
    TitleAnswer,
    TldrAnswer,
    accepted_title,
    build_overview_prompt,
    needs_overview,
    needs_title_check,
    needs_tldr,
    overview_output_type,
)
from api.domains.stories.service.texts import STORY_UPDATED, TOP_STORIES_UPDATED
from api.platform.llm import HAIKU_MODEL, build_agent
from api.platform.pubsub import publish_story_event, publish_top_stories_event

logger = logging.getLogger(__name__)

_MODEL_NAME = HAIKU_MODEL

_SYSTEM_PROMPT = (
    "You keep the overview of a developing news story. You get the story's "
    "title and the headlines of its updates, oldest first, each with the "
    "date it was first reported, then one or two tasks.\n"
    "TLDR, when asked: what a reader needs to know to catch up. Write 2 to 3 "
    "sentences. The first gives the background: what the story is about and "
    "how it started. The rest say where things stand now, drawing on the "
    "latest updates. Don't just repeat the latest headline. Use only facts "
    "the headlines state. Write neutrally, in the style of a wire-service "
    "brief. Don't use relative dates such as 'yesterday', 'this week' or "
    "'recently', since the text is read days later; give a date only when it "
    "matters. Don't mention updates, headlines or sources.\n"
    "Title check, when asked: a story title names who and what the whole "
    "story is about, neutrally, in 8 words or fewer, and not its latest "
    "outcome (for example 'Jensen Huang scandal at Nvidia', not 'Huang "
    "resigns'). Readers recognise a story by its title, so keep it unless it "
    "is clearly out of date. Set title_verdict to keep, or to the reason it "
    "is out of date:\n"
    "- subject_changed: the story is now mainly about someone or something "
    "the title doesn't name.\n"
    "- scope_changed: the story has grown well beyond what the title covers.\n"
    "- misleading: the title states or implies something the updates now "
    "contradict.\n"
    "These are not reasons to change it: a better wording is possible; a new "
    "development or outcome happened; the title is a bit vague. When unsure, "
    "answer keep. Write a new title only when the verdict isn't keep, "
    "following the same rules. Don't use quotation marks."
)


@lru_cache
def _get_agent() -> Agent:
    return build_agent(_MODEL_NAME, _SYSTEM_PROMPT, effort="low")


async def generate_story_overview(
    prompt: str, output_type: type[BaseModel]
) -> BaseModel:
    """One Claude call. Kept apart so tests can mock it instead of the LLM."""
    result = await _get_agent().run(prompt, output_type=output_type)
    return result.output


async def stories_needing_overview(story_ids: list[str], db: AsyncSession) -> list[str]:
    """The stories among `story_ids` that `needs_overview`, sorted."""
    states = await select_overview_states(story_ids, db)
    return [
        state.story_id
        for state in states
        if needs_overview(state.update_count, state.overview_update_count)
    ]


async def find_active_stories_needing_tldr(
    since: datetime, db: AsyncSession
) -> list[str]:
    """The stories active from `since` on that `needs_tldr` and
    `needs_overview`: those the TLDR backfill (KER-284) writes, sorted.
    Stories already written for their current update count are left out,
    so a re-run does nothing for them."""
    states = await select_overview_states(await select_active_story_ids(since, db), db)
    return [
        state.story_id
        for state in states
        if needs_tldr(state.update_count)
        and needs_overview(state.update_count, state.overview_update_count)
    ]


async def find_stories_needing_overview(
    entry_ids: list[str], db: AsyncSession
) -> list[str]:
    """The stories the run's articles are in that `needs_overview`."""
    story_ids = await select_story_ids_of_entries(entry_ids, db)
    return await stories_needing_overview(story_ids, db)


async def write_story_overview(
    story_id: str, db: AsyncSession, *, check_title: bool = True
) -> bool:
    """Writes the story's overview if it still needs one. Returns whether
    its TLDR or title changed. Raises when the call fails, storing nothing.
    `check_title=False` writes only the TLDR: the backfill (KER-284) uses
    it so it can't rewrite many titles at once."""
    context = await select_overview_context(story_id, db)
    if context is None:
        return False
    update_count = len(context.updates)
    if not needs_overview(update_count, context.overview_update_count):
        return False

    ask_tldr = needs_tldr(update_count)
    ask_title = check_title and needs_title_check(
        context.title, context.title_updated_at, datetime.now(UTC)
    )
    tldr: str | None = None
    new_title: str | None = None
    if ask_tldr or ask_title:
        answer = await generate_story_overview(
            build_overview_prompt(context, ask_title=ask_title, ask_tldr=ask_tldr),
            overview_output_type(ask_title=ask_title, ask_tldr=ask_tldr),
        )
        if isinstance(answer, TldrAnswer):
            tldr = answer.tldr
        if isinstance(answer, TitleAnswer) and context.title is not None:
            new_title = _revised_title(story_id, context.title, answer)

    await update_story_overview(story_id, tldr, update_count, db, new_title=new_title)
    changed = tldr != context.tldr or new_title is not None
    if changed:
        await publish_story_event(story_id, STORY_UPDATED, {"update_ids": []})
    logger.info(
        "Story overview for %s at %d updates%s%s",
        story_id,
        update_count,
        ", TLDR changed" if tldr != context.tldr else "",
        ", title changed" if new_title is not None else "",
    )
    return changed


def _revised_title(story_id: str, current: str, answer: TitleAnswer) -> str | None:
    """The answer's new title if `accepted_title` takes it, logging every
    change and every rejected one."""
    new_title = accepted_title(answer, current)
    if new_title is not None:
        logger.info(
            "Story %s title changed (%s): %r -> %r",
            story_id,
            answer.title_verdict,
            current,
            new_title,
        )
    elif answer.title_verdict != "keep":
        logger.info(
            "Story %s title kept: %s answer %r is too close to %r",
            story_id,
            answer.title_verdict,
            answer.title,
            current,
        )
    return new_title


async def notify_overviews_changed(story_ids: list[str]) -> None:
    """Tells anyone with Top stories open that these stories' TLDR or title
    changed. One event for the whole run, not one per story."""
    await publish_top_stories_event(TOP_STORIES_UPDATED, {"story_ids": story_ids})
