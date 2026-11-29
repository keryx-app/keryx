"""`refresh_user_feed_cache_on_login`: rebuilds a reader's feed cache on
`news/user.logged-in` (no debounce, so a login always refreshes) and asks for
text for their Top stories."""

import inngest
from api.domains.ranking.service.feed import refresh_feed_cache_for_user
from api.domains.ranking.service.story_texts import request_story_texts
from api.platform.database import SessionLocal
from api.platform.inngest_client import get_inngest_client


@get_inngest_client().create_function(
    fn_id="refresh-user-feed-cache-on-login",
    trigger=inngest.TriggerEvent(event="news/user.logged-in"),
)
async def refresh_user_feed_cache_on_login(ctx: inngest.Context) -> None:
    """Not debounced: a login is a single event, and a debounce would delay
    the returning reader's refresh."""
    user_id = ctx.event.data["user_id"]

    async def refresh() -> None:
        async with SessionLocal() as db:
            await refresh_feed_cache_for_user(user_id, db)
            await request_story_texts([user_id], db)

    await ctx.step.run("refresh", refresh)
