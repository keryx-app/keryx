"""Newsletter delivery. `schedule_newsletters`, every hour, records a delivery
for each reader whose newsletter is due
(`api.domains.newsletters.service.delivery.schedule_due_newsletters`) and
emits one `newsletter/requested` event per new delivery. `deliver_newsletter`
handles each event in three steps (prepare, generate, send), so a retried
send never writes the summary again; `mark_newsletter_delivery_failed`
records the final error."""

from datetime import UTC, datetime

import inngest
from api.domains.newsletters.service.delivery import (
    fail_newsletter_delivery,
    generate_newsletter,
    prepare_newsletter,
    schedule_due_newsletters,
    send_newsletter,
)
from api.platform.database import SessionLocal
from api.platform.inngest_client import get_inngest_client

_NEWSLETTER_DELIVERY_RETRIES = 3


_NEWSLETTER_DELIVERY_CONCURRENCY_LIMIT = 5


@get_inngest_client().create_function(
    fn_id="schedule-newsletters",
    trigger=inngest.TriggerCron(cron="0 * * * *"),
)
async def schedule_newsletters(ctx: inngest.Context) -> None:
    async def schedule() -> list[str]:
        async with SessionLocal() as db:
            return await schedule_due_newsletters(datetime.now(UTC), db)

    # Its own step so a failed event send retries without scheduling again:
    # the deliveries are already committed and `next_send_at` has moved on.
    delivery_ids = await ctx.step.run("schedule-due-newsletters", schedule)
    if not delivery_ids:
        return

    await ctx.step.send_event(
        "request-newsletter-deliveries",
        [
            # Inngest drops a repeat event with the same id, so re-sending
            # after a retried step never requests the same delivery twice.
            inngest.Event(
                id=f"newsletter-requested-{delivery_id}",
                name="newsletter/requested",
                data={"delivery_id": delivery_id},
            )
            for delivery_id in delivery_ids
        ],
    )


async def mark_newsletter_delivery_failed(ctx: inngest.Context) -> None:
    """`deliver-newsletter`'s failure handler: once a step has used up its
    retries, records the delivery as failed with the last error."""
    delivery_id = ctx.event.data["event"]["data"]["delivery_id"]
    error = (ctx.event.data.get("error") or {}).get("message") or "Delivery failed"
    async with SessionLocal() as db:
        await fail_newsletter_delivery(delivery_id, error, db)


@get_inngest_client().create_function(
    fn_id="deliver-newsletter",
    trigger=inngest.TriggerEvent(event="newsletter/requested"),
    retries=_NEWSLETTER_DELIVERY_RETRIES,
    concurrency=[inngest.Concurrency(limit=_NEWSLETTER_DELIVERY_CONCURRENCY_LIMIT)],
    on_failure=mark_newsletter_delivery_failed,
)
async def deliver_newsletter(ctx: inngest.Context) -> None:
    delivery_id = ctx.event.data["delivery_id"]

    async def prepare() -> dict | None:
        async with SessionLocal() as db:
            return await prepare_newsletter(delivery_id, db)

    prepared = await ctx.step.run("prepare", prepare)
    if prepared is None:
        return

    async def generate() -> bool:
        async with SessionLocal() as db:
            return await generate_newsletter(
                delivery_id, prepared["summary_id"], prepared["topics"], db
            )

    # Separate steps: Inngest memoises each one, so a retried `send` doesn't
    # run the LLM again.
    if not await ctx.step.run("generate", generate):
        return

    async def send() -> None:
        async with SessionLocal() as db:
            await send_newsletter(delivery_id, db)

    await ctx.step.run("send", send)
