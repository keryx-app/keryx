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
from api.inngest.functions import tag_news_entries


def mount_inngest(app: fastapi.FastAPI) -> None:
    inngest.fast_api.serve(
        app, get_inngest_client(), [tag_news_entries], serve_path="/inngest"
    )
