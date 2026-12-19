"""`prune_chat_messages`, daily at 04:00 UTC: deletes story chat questions
and answers older than 90 days (`api.domains.chat.service.retention`)."""

import inngest
from api.domains.chat.service.retention import prune_chat_messages as prune
from api.inngest.functions.steps import run_in_session
from api.platform.inngest_client import get_inngest_client


@get_inngest_client().create_function(
    fn_id="prune-chat-messages",
    trigger=inngest.TriggerCron(cron="0 4 * * *"),
    retries=2,
    concurrency=[inngest.Concurrency(limit=1)],
)
async def prune_chat_messages(ctx: inngest.Context) -> int:
    return await run_in_session(ctx, "prune-chat-messages", prune)
