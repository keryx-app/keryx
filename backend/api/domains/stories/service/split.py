"""Splitting oversized stories back into separate events (KER-291).

Before KER-290, story matching joined an article to any story holding one
article within the similarity cutoff, so some stories chained from one
event to unrelated ones (a CEO scandal, then market wraps, then a central
bank's rate hike). New articles no longer chain, but those stories stay
mixed. The one-off script `scripts/split_oversized_stories.py` uses this
module to clean them up:

1. `find_stories_to_split`: stories active in the last
   `SPLIT_WINDOW_DAYS` days with at least `MIN_UPDATES` updates.
2. `plan_story_split`: replays one story's updates oldest first into groups,
   one Claude call per update after the first (rules in
   `api.domains.stories.rules.split_rules`). Writes nothing.
3. `apply_story_split`: the first group stays the story (its id,
   bookmarks and updates). Every other group becomes a new story; its
   updates keep their ids. Each regrouped story with two or more updates
   gets a title written from its update headlines, then the overview
   writes TLDRs afresh. A failed title or TLDR call is logged and skipped.

The next ingestion run recomputes Top stories candidates and feed caches.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.split import (
    clear_story_overview,
    move_updates_to_new_story,
    select_split_updates,
    select_stories_to_split,
)
from api.domains.stories.crud.updates import update_story_title
from api.domains.stories.rules.match_rules import (
    MAX_CANDIDATES,
    build_match_prompt,
    read_match_decision,
)
from api.domains.stories.rules.split_rules import (
    group_candidate,
    pick_group,
    title_headlines,
    update_name,
    update_summary,
)
from api.domains.stories.service.grouping import (
    decide_story_match,
    generate_group_title,
)
from api.domains.stories.service.overview import write_story_overview
from api.domains.stories.types import SplitUpdateItem

logger = logging.getLogger(__name__)

MIN_UPDATES = 10
SPLIT_WINDOW_DAYS = 14


@dataclass
class SplitPlan:
    story_id: str
    # Update ids per group, oldest group first; the first stays the story.
    groups: list[list[str]]

    @property
    def splits(self) -> bool:
        return len(self.groups) > 1


class _Group:
    """A group being built: its updates and their articles' unit vectors."""

    def __init__(self, update: SplitUpdateItem):
        self.updates: list[SplitUpdateItem] = []
        self._vectors: list[np.ndarray] = []
        self.add(update)

    def add(self, update: SplitUpdateItem) -> None:
        self.updates.append(update)
        self._vectors.extend(_unit_vectors(update))

    def best_score(self, vectors: list[np.ndarray]) -> float:
        """The best cosine similarity between `vectors` and this group's
        articles; -1 when either side has none."""
        if not vectors or not self._vectors:
            return -1.0
        return float((np.vstack(self._vectors) @ np.vstack(vectors).T).max())


def _unit_vectors(update: SplitUpdateItem) -> list[np.ndarray]:
    vectors = []
    for embedding in update.embeddings:
        vector = np.asarray(embedding, dtype=np.float32)
        norm = float(np.linalg.norm(vector))
        if norm:
            vectors.append(vector / norm)
    return vectors


async def find_stories_to_split(db: AsyncSession) -> list[str]:
    since = datetime.now(UTC) - timedelta(days=SPLIT_WINDOW_DAYS)
    return await select_stories_to_split(since, MIN_UPDATES, db)


async def plan_story_split(story_id: str, db: AsyncSession) -> SplitPlan:
    """Replays the story's updates into groups (step 2 of the module
    docstring). Raises when a Claude call fails, so a story is planned
    whole or not at all."""
    updates = await select_split_updates(story_id, db)
    if not updates:
        return SplitPlan(story_id=story_id, groups=[])
    groups = [_Group(updates[0])]
    for update in updates[1:]:
        vectors = _unit_vectors(update)
        ranked = sorted(
            range(len(groups)),
            key=lambda key: (-groups[key].best_score(vectors), key),
        )[:MAX_CANDIDATES]
        candidates = [group_candidate(key, groups[key].updates) for key in ranked]
        decision = await decide_story_match(
            build_match_prompt(update_name(update), update_summary(update), candidates)
        )
        key = pick_group(read_match_decision(candidates, decision))
        if key is None:
            groups.append(_Group(update))
        else:
            groups[key].add(update)
    plan = SplitPlan(
        story_id=story_id,
        groups=[[u.id for u in group.updates] for group in groups],
    )
    logger.info(
        "Planned split of story %s: %d updates into %d groups (main keeps %d)",
        story_id,
        len(updates),
        len(plan.groups),
        len(plan.groups[0]),
    )
    return plan


async def describe_plan(plan: SplitPlan, db: AsyncSession) -> list[str]:
    """Readable lines for a dry run: each group with its update headlines."""
    by_id = {u.id: u for u in await select_split_updates(plan.story_id, db)}
    lines = [f"Story {plan.story_id}: {len(plan.groups)} groups"]
    for index, group in enumerate(plan.groups):
        label = "main" if index == 0 else f"new {index}"
        lines.append(f"  [{label}] {len(group)} updates")
        lines.extend(
            f"    - {update_name(by_id[update_id])}"
            for update_id in group
            if update_id in by_id
        )
    return lines


async def apply_story_split(plan: SplitPlan, db: AsyncSession) -> list[str]:
    """Applies `plan` (step 3 of the module docstring). Update ids that are
    no longer in the story are skipped, so a plan from an earlier dry run
    stays safe to apply. Returns the ids of the stories it created."""
    current = {u.id: u for u in await select_split_updates(plan.story_id, db)}
    groups = [
        [current[update_id] for update_id in group if update_id in current]
        for group in plan.groups
    ]
    groups = [group for group in groups if group]
    if len(groups) < 2:
        return []

    regrouped: list[tuple[str, list[SplitUpdateItem]]] = [(plan.story_id, groups[0])]
    for group in groups[1:]:
        new_id = await move_updates_to_new_story(
            [u.id for u in group], group[0].tag_id, db
        )
        regrouped.append((new_id, group))

    await clear_story_overview(plan.story_id, db)
    for story_id, group in regrouped:
        try:
            if len(group) >= 2:
                title = await generate_group_title(title_headlines(group))
                await update_story_title(story_id, title, db)
            await write_story_overview(story_id, db, check_title=False)
        except Exception:
            # The split itself is stored. An untitled story gets its title
            # at its next update assignment, and the cleared TLDR is written
            # by the next overview run that touches it.
            logger.exception("Couldn't retitle split story %s", story_id)

    created = [story_id for story_id, _ in regrouped[1:]]
    logger.info(
        "Split story %s: kept %d updates, %d new stories",
        plan.story_id,
        len(groups[0]),
        len(created),
    )
    return created
