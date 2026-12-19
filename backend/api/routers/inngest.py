"""Serves Inngest's function execution/sync requests.

Mounted directly on the FastAPI app in `api.main` (not via
`app.include_router`, since `inngest.fast_api.serve` registers its own
routes on whatever object it's given) and not under `/admin` -- Inngest
authenticates these requests with its own signing key
(`INNGEST_SIGNING_KEY`), not the `X-API-Key` admin dependency the rest of
`/admin` uses.
"""

import fastapi
import inngest.fast_api

from api.inngest.functions.chat_retention import prune_chat_messages
from api.inngest.functions.entity_signals import learn_entity_signals
from api.inngest.functions.feed_cache import refresh_user_feed_cache_on_login
from api.inngest.functions.ingestion import process_ingested_entries
from api.inngest.functions.newsletters import deliver_newsletter, schedule_newsletters
from api.inngest.functions.resplit import resplit_recent_stories
from api.inngest.functions.story_texts import generate_story_texts
from api.platform.inngest_client import get_inngest_client


def mount_inngest(app: fastapi.FastAPI) -> None:
    client = get_inngest_client()

    # In production the app sits behind the edge's Traefik, which strips
    # `/api` before forwarding (see edge/dynamic.yml) -- so the URL Inngest
    # Cloud needs to call back is `/api/inngest`, not the internal `/inngest`
    # path this route is actually served on, or every sync/step-execution
    # call after the first lands on the frontend's catch-all route instead
    # of here. Locally, the Inngest Dev Server connects directly to this
    # container with no proxy in between, so no correction is needed.
    public_path = "/api/inngest" if client.is_production else None

    inngest.fast_api.serve(
        app,
        client,
        [
            process_ingested_entries,
            refresh_user_feed_cache_on_login,
            generate_story_texts,
            schedule_newsletters,
            deliver_newsletter,
            learn_entity_signals,
            resplit_recent_stories,
            prune_chat_messages,
        ],
        serve_path="/inngest",
        public_path=public_path,
    )
