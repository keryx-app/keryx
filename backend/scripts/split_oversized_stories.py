"""One-off cleanup (KER-291): splits stories that chained unrelated events
back into separate stories.

Before KER-290, story matching could chain one event into unrelated ones (the
Nvidia CEO scandal grew into the Fed's rate hike, China's air show and data
breaches). This re-checks every story active in the last 14 days with at
least 10 updates: it replays the story's updates oldest first through the
"same story?" check, keeps the first event as the story, and moves the
updates of every other event into a story of their own
(`api.domains.stories.service.split`).

A dry run plans every story (one Claude call per update), prints the groups
and saves the plan. Applying that file moves exactly what was reviewed,
without new Claude calls. In production, from the backend container:

    railway ssh --service backend
    uv run python -m scripts.split_oversized_stories --dry-run --plan-file split.json
    uv run python -m scripts.split_oversized_stories --apply --plan-file split.json

`--story <id>` limits either step to one story. Applying is safe to repeat:
updates already moved out of a story are skipped.
"""

import argparse
import asyncio
import json
import logging
from pathlib import Path

from api.domains.stories.service.split import (
    SplitPlan,
    apply_story_split,
    describe_plan,
    find_stories_to_split,
    plan_story_split,
)
from api.inngest.functions.steps import attempt_entry
from api.platform.database import SessionLocal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def plan_stories(story_ids: list[str], plan_file: Path) -> None:
    plans: dict[str, list[list[str]]] = {}

    async def plan_one(story_id: str) -> None:
        async with SessionLocal() as db:
            plan = await plan_story_split(story_id, db)
            if plan.splits:
                print("\n".join(await describe_plan(plan, db)), flush=True)
                plans[story_id] = plan.groups
            else:
                print(f"Story {story_id}: nothing to split", flush=True)

    for index, story_id in enumerate(story_ids, start=1):
        logger.info("Planning story %d of %d", index, len(story_ids))
        await attempt_entry(lambda story_id=story_id: plan_one(story_id), story_id)

    plan_file.write_text(json.dumps(plans, indent=2))
    moving = sum(len(group) for groups in plans.values() for group in groups[1:])
    logger.info(
        "%d of %d stories split; %d updates would move. Plan saved to %s",
        len(plans),
        len(story_ids),
        moving,
        plan_file,
    )


async def apply_plans(plan_file: Path, only_story: str | None) -> None:
    plans = json.loads(plan_file.read_text())
    if only_story is not None:
        plans = {k: v for k, v in plans.items() if k == only_story}
    created = 0
    for story_id, groups in plans.items():
        async with SessionLocal() as db:
            created += len(
                await apply_story_split(SplitPlan(story_id=story_id, groups=groups), db)
            )
    logger.info("Split %d stories into %d new stories", len(plans), created)


async def run(apply: bool, plan_file: Path, story: str | None) -> None:
    if apply:
        await apply_plans(plan_file, story)
        return
    if story is not None:
        story_ids = [story]
    else:
        async with SessionLocal() as db:
            story_ids = await find_stories_to_split(db)
    logger.info("Found %d stories to check", len(story_ids))
    await plan_stories(story_ids, plan_file)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="plan the splits, print them and save the plan; change nothing",
    )
    mode.add_argument(
        "--apply", action="store_true", help="apply a plan saved by --dry-run"
    )
    parser.add_argument("--plan-file", type=Path, default=Path("split_plan.json"))
    parser.add_argument("--story", help="only this story id")
    args = parser.parse_args()
    asyncio.run(run(args.apply, args.plan_file, args.story))


if __name__ == "__main__":
    main()
