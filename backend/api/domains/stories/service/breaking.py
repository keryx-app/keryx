"""Flags breaking story updates (KER-261).

Runs once per ingest run, after story matching and update assignment
(`flag-breaking-updates` in `process_ingested_entries`). It picks the
updates nobody has judged yet whose first article is under
`BREAKING_WINDOW` old (so new stories and new developments alike, never the
backlog), and asks Claude Haiku 5.5 about them in batches of
`BATCH_SIZE`. Each update is judged once. A failed call leaves its batch
unjudged, so the next run tries again while the updates are still recent.

How the prompt and answer are read lives in
`api.domains.stories.rules.breaking_rules`. Other domains use
`actively_breaking_condition` (SQL) or `is_actively_breaking` (Python) to
apply the 24-hour window the same way.
"""

import logging
from datetime import datetime
from functools import lru_cache

from pydantic_ai import Agent
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from api.domains.stories.crud.breaking import (
    build_actively_breaking_condition,
    select_actively_breaking_update_ids,
    select_breaking_candidates,
    update_breaking_verdicts,
)
from api.domains.stories.rules.breaking_rules import (
    BREAKING_WINDOW,
    BreakingDecision,
    build_breaking_prompt,
    read_breaking_verdicts,
)
from api.domains.stories.rules.breaking_rules import (
    is_actively_breaking as _is_actively_breaking,
)
from api.platform.llm import HAIKU_MODEL, build_agent

logger = logging.getLogger(__name__)

_MODEL_NAME = HAIKU_MODEL

BATCH_SIZE = 25
MAX_UPDATES_PER_RUN = 200
"""Caps one run's work; anything left is judged by the next run."""

_SYSTEM_PROMPT = (
    "You decide which news updates are breaking news: a sudden event of "
    "world importance that every reader should see, whatever their "
    "interests or where they live. Each update comes with its articles' "
    "titles and, when it belongs to an ongoing story, the story's title and "
    "earlier updates.\n"
    "The bar is world news: the event would lead the front pages and "
    "homepages of major international outlets across the world today, not "
    "only in its own country or region. Ask: would a reader on another "
    "continent, with no ties to the place, need to know about it now? A "
    "serious, deadly event can still fall short of that bar.\n"
    "Only events at the top of their kind can be breaking, when the update "
    "reports a new, sudden event:\n"
    "- a catastrophic natural disaster (a major earthquake or tsunami, a "
    "hurricane or flood devastating a large region, an eruption forcing "
    "mass evacuations) with hundreds of deaths or a whole city or region "
    "hit;\n"
    "- a catastrophic accident: a passenger airliner crash, a nuclear "
    "accident, or another disaster killing hundreds;\n"
    "- a mass-casualty terror attack that shocks the world, such as a "
    "coordinated attack on a major city;\n"
    "- a sudden geopolitical shock: war breaking out or a strike opening a "
    "new conflict between states, a successful coup, a head of state or "
    "government killed or dying.\n"
    "Not breaking, even when people die: regional or local incidents that "
    "are mostly national news, such as road, tunnel, mine, factory and fire "
    "accidents, building collapses, local floods and storms, militant "
    "attacks, kidnappings, hostage-takings and shootings in one place, "
    "crime and protests.\n"
    "In an ongoing story (it has earlier updates), only a decisive turning "
    "point is breaking: war declared or ended, a ceasefire or peace deal "
    "signed, a capital falling, nuclear weapon use, a head of state killed. "
    "Routine strikes, battles, negotiations, statements, sanctions and "
    "casualty updates in an ongoing conflict are never breaking, however "
    "serious.\n"
    "Never breaking: market moves, company news, resignations, election "
    "results, court rulings, sport, celebrity news, policy announcements, "
    "analysis, opinion, anniversaries and follow-ups.\n"
    "When unsure, it is not breaking. Breaking news is rare: on most days "
    "no update, or only one or two, is breaking.\n"
    "Answer one verdict per update, using its label (B1, B2, ...)."
)


@lru_cache
def _get_agent() -> Agent:
    return build_agent(_MODEL_NAME, _SYSTEM_PROMPT, effort="low")


async def decide_breaking(prompt: str) -> BreakingDecision:
    """One Claude call. Kept apart so tests can mock it instead of the LLM."""
    result = await _get_agent().run(prompt, output_type=BreakingDecision)
    return result.output


async def flag_breaking_updates(now: datetime, db: AsyncSession) -> int:
    """Judges the recent updates waiting for a verdict and stores the
    verdicts. Returns how many were judged breaking."""
    candidates = await select_breaking_candidates(
        now - BREAKING_WINDOW, MAX_UPDATES_PER_RUN, db
    )
    judged = breaking = 0
    for start in range(0, len(candidates), BATCH_SIZE):
        batch = candidates[start : start + BATCH_SIZE]
        try:
            decision = await decide_breaking(build_breaking_prompt(batch))
        except Exception:
            logger.exception(
                "Breaking call failed; %d updates stay unjudged", len(batch)
            )
            continue
        verdicts = read_breaking_verdicts(batch, decision)
        await update_breaking_verdicts(verdicts, now, db)
        judged += len(verdicts)
        breaking += sum(verdicts.values())
    logger.info(
        "Judged %d of %d updates for breaking news: %d breaking",
        judged,
        len(candidates),
        breaking,
    )
    return breaking


def actively_breaking_condition(now: datetime) -> ColumnElement[bool]:
    """SQL condition on `StoryUpdate`: breaking, first article under 24h old
    at `now`."""
    return build_actively_breaking_condition(now)


async def record_breaking_verdicts(
    verdicts: dict[str, bool], judged_at: datetime, db: AsyncSession
) -> None:
    """Stores verdicts as `flag_breaking_updates` would. For test setup
    (the e2e-only `/testing/story-updates/breaking`)."""
    await update_breaking_verdicts(verdicts, judged_at, db)


async def actively_breaking_update_ids(
    update_ids: list[str], now: datetime, db: AsyncSession
) -> set[str]:
    """Which of `update_ids` are breaking and under 24 hours old at `now`."""
    return await select_actively_breaking_update_ids(update_ids, now, db)


def is_actively_breaking(
    is_breaking: bool, first_entry_at: datetime, now: datetime
) -> bool:
    return _is_actively_breaking(is_breaking, first_entry_at, now)
