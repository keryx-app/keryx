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

from api.inngest.client import get_inngest_client
from api.inngest.functions import (
    deliver_newsletter,
    extract_news_content,
    generate_summary,
    group_news_entries,
    refresh_feed_caches,
    refresh_user_feed_cache,
    schedule_newsletters,
    tag_news_entries,
)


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
            extract_news_content,
            tag_news_entries,
            group_news_entries,
            refresh_user_feed_cache,
            refresh_feed_caches,
            generate_summary,
            schedule_newsletters,
            deliver_newsletter,
        ],
        serve_path="/inngest",
        public_path=public_path,
    )
