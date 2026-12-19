"""`learn_entity_signals`, daily at 03:00 UTC: learns each reader's entity
interests from the last 30 days of article opens
(`api.domains.engagement.service.entity_signals`). One step to prepare the
run, one per `_ENTITY_SIGNAL_USERS_PER_STEP` readers, and one to prune rows
older than the run."""

import uuid
from datetime import UTC, datetime
from itertools import batched

import inngest
from api.domains.engagement.service.entity_signals import (
    EntitySignalRun,
    learn_entity_signals_for_user,
    prepare_entity_signal_run,
    prune_entity_signals,
)
from api.inngest.functions.steps import (
    attempt_entry,
    in_session,
    raise_if_all_failed,
    run_in_session,
)
from api.platform.inngest_client import get_inngest_client

_INGESTION_RETRIES = 2


_ENTITY_SIGNAL_USERS_PER_STEP = 25


@get_inngest_client().create_function(
    fn_id="learn-entity-signals",
    trigger=inngest.TriggerCron(cron="0 3 * * *"),
    retries=_INGESTION_RETRIES,
    concurrency=[inngest.Concurrency(limit=1)],
)
async def learn_entity_signals(ctx: inngest.Context) -> None:
    async def prepare() -> dict:
        run = await in_session(prepare_entity_signal_run, datetime.now(UTC))
        return run.model_dump(mode="json")

    run = EntitySignalRun.model_validate(await ctx.step.run("prepare-run", prepare))

    async def learn_one(user_id: uuid.UUID) -> None:
        await in_session(learn_entity_signals_for_user, user_id, run)

    for index, chunk in enumerate(batched(run.user_ids, _ENTITY_SIGNAL_USERS_PER_STEP)):

        async def learn_chunk(chunk=chunk) -> None:
            succeeded = [
                await attempt_entry(
                    lambda user_id=user_id: learn_one(user_id),
                    f"learn entity signals for {user_id}",
                )
                for user_id in chunk
            ]
            raise_if_all_failed(succeeded, "learn entity signals")

        await ctx.step.run(f"learn-chunk-{index}", learn_chunk)

    await run_in_session(ctx, "prune-stale-signals", prune_entity_signals, run)
