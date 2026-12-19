"""Unit tests for the Inngest serving route setup (api/routers/inngest.py).

`api.routers.inngest` imports `api.inngest.functions`, which imports
`api.platform.database` -- and that eagerly constructs `DatabaseSettings()` at import
time (see `tests/integration/conftest.py` for the same rationale), which
needs POSTGRES_USER/POSTGRES_PASSWORD set just to collect this file. Set
before the `api.routers.inngest` import, not after -- otherwise the module
import itself fails before any test or patch runs.
"""

import os

os.environ.setdefault("POSTGRES_USER", "test")
os.environ.setdefault("POSTGRES_PASSWORD", "test")

from unittest.mock import Mock, patch  # noqa: E402

from api.routers.inngest import mount_inngest  # noqa: E402

_FAKE_PROCESS_INGESTED_FUNCTION = Mock(name="process_ingested_entries")
_FAKE_REFRESH_ON_LOGIN_FUNCTION = Mock(name="refresh_user_feed_cache_on_login")
_FAKE_GENERATE_STORY_TEXTS_FUNCTION = Mock(name="generate_story_texts")
_FAKE_SCHEDULE_NEWSLETTERS_FUNCTION = Mock(name="schedule_newsletters")
_FAKE_DELIVER_NEWSLETTER_FUNCTION = Mock(name="deliver_newsletter")
_FAKE_LEARN_ENTITY_SIGNALS_FUNCTION = Mock(name="learn_entity_signals")
_FAKE_RESPLIT_STORIES_FUNCTION = Mock(name="resplit_recent_stories")
_FAKE_PRUNE_CHAT_FUNCTION = Mock(name="prune_chat_messages")


def test_mount_inngest_sets_public_path_in_production_mode():
    """In production the app sits behind the edge's Traefik, which strips
    `/api` before forwarding -- so the URL Inngest Cloud needs to call back
    is `/api/inngest`, not the internal `/inngest` path the app itself is
    served on."""
    mock_client = Mock(is_production=True)
    with (
        patch("api.routers.inngest.get_inngest_client", return_value=mock_client),
        patch(
            "api.routers.inngest.process_ingested_entries",
            _FAKE_PROCESS_INGESTED_FUNCTION,
        ),
        patch(
            "api.routers.inngest.refresh_user_feed_cache_on_login",
            _FAKE_REFRESH_ON_LOGIN_FUNCTION,
        ),
        patch(
            "api.routers.inngest.generate_story_texts",
            _FAKE_GENERATE_STORY_TEXTS_FUNCTION,
        ),
        patch(
            "api.routers.inngest.schedule_newsletters",
            _FAKE_SCHEDULE_NEWSLETTERS_FUNCTION,
        ),
        patch(
            "api.routers.inngest.deliver_newsletter",
            _FAKE_DELIVER_NEWSLETTER_FUNCTION,
        ),
        patch(
            "api.routers.inngest.learn_entity_signals",
            _FAKE_LEARN_ENTITY_SIGNALS_FUNCTION,
        ),
        patch(
            "api.routers.inngest.resplit_recent_stories",
            _FAKE_RESPLIT_STORIES_FUNCTION,
        ),
        patch(
            "api.routers.inngest.prune_chat_messages",
            _FAKE_PRUNE_CHAT_FUNCTION,
        ),
        patch("api.routers.inngest.inngest.fast_api.serve") as mock_serve,
    ):
        mount_inngest(app="fake-app")

    mock_serve.assert_called_once_with(
        "fake-app",
        mock_client,
        [
            _FAKE_PROCESS_INGESTED_FUNCTION,
            _FAKE_REFRESH_ON_LOGIN_FUNCTION,
            _FAKE_GENERATE_STORY_TEXTS_FUNCTION,
            _FAKE_SCHEDULE_NEWSLETTERS_FUNCTION,
            _FAKE_DELIVER_NEWSLETTER_FUNCTION,
            _FAKE_LEARN_ENTITY_SIGNALS_FUNCTION,
            _FAKE_RESPLIT_STORIES_FUNCTION,
            _FAKE_PRUNE_CHAT_FUNCTION,
        ],
        serve_path="/inngest",
        public_path="/api/inngest",
    )


def test_mount_inngest_omits_public_path_outside_production():
    """Locally, the Inngest Dev Server connects directly to the backend
    container (e.g. http://api_app:8000/inngest) with no proxy in between,
    so no path-rewriting correction is needed."""
    mock_client = Mock(is_production=False)
    with (
        patch("api.routers.inngest.get_inngest_client", return_value=mock_client),
        patch(
            "api.routers.inngest.process_ingested_entries",
            _FAKE_PROCESS_INGESTED_FUNCTION,
        ),
        patch(
            "api.routers.inngest.refresh_user_feed_cache_on_login",
            _FAKE_REFRESH_ON_LOGIN_FUNCTION,
        ),
        patch(
            "api.routers.inngest.generate_story_texts",
            _FAKE_GENERATE_STORY_TEXTS_FUNCTION,
        ),
        patch(
            "api.routers.inngest.schedule_newsletters",
            _FAKE_SCHEDULE_NEWSLETTERS_FUNCTION,
        ),
        patch(
            "api.routers.inngest.deliver_newsletter",
            _FAKE_DELIVER_NEWSLETTER_FUNCTION,
        ),
        patch(
            "api.routers.inngest.learn_entity_signals",
            _FAKE_LEARN_ENTITY_SIGNALS_FUNCTION,
        ),
        patch(
            "api.routers.inngest.resplit_recent_stories",
            _FAKE_RESPLIT_STORIES_FUNCTION,
        ),
        patch(
            "api.routers.inngest.prune_chat_messages",
            _FAKE_PRUNE_CHAT_FUNCTION,
        ),
        patch("api.routers.inngest.inngest.fast_api.serve") as mock_serve,
    ):
        mount_inngest(app="fake-app")

    mock_serve.assert_called_once_with(
        "fake-app",
        mock_client,
        [
            _FAKE_PROCESS_INGESTED_FUNCTION,
            _FAKE_REFRESH_ON_LOGIN_FUNCTION,
            _FAKE_GENERATE_STORY_TEXTS_FUNCTION,
            _FAKE_SCHEDULE_NEWSLETTERS_FUNCTION,
            _FAKE_DELIVER_NEWSLETTER_FUNCTION,
            _FAKE_LEARN_ENTITY_SIGNALS_FUNCTION,
            _FAKE_RESPLIT_STORIES_FUNCTION,
            _FAKE_PRUNE_CHAT_FUNCTION,
        ],
        serve_path="/inngest",
        public_path=None,
    )
