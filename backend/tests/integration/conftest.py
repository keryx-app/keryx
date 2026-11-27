"""Shared fixtures for integration tests.

Integration tests exercise the real async database layer end to end against a
live Postgres instance -- no mocking of the DB session or the data-access
layer -- because the behavior under test (e.g. unique-constraint conflict
handling) can only be observed against a real database engine.

## DB connection

Connection settings are read the exact same way the app reads them, via
`api.settings.DatabaseSettings` (`POSTGRES_USER` / `POSTGRES_PASSWORD` /
`POSTGRES_HOST` / `POSTGRES_PORT` / `POSTGRES_DB`). For local development the
repo's root `docker-compose.yaml` `postgres` service exposes Postgres on
`localhost:5433` with `kerykes_user` / `kerykes_pass`, and integration tests
target the `kerykes_test_db` database on that *same* server -- a separate
database from `kerykes_db`, which is what local dev (`just dev`) uses. This
keeps integration test runs from ever reading, writing, or truncating tables
your local dev environment is using. `kerykes_test_db` isn't created by
Postgres on container startup (only `POSTGRES_DB` is), so create and migrate
it once via `just test-db-setup` before running tests the first time (or
whenever migrations change).

Those values are set here via `os.environ.setdefault` so `uv run pytest
tests/integration` works out of the box against `docker compose up -d
postgres`, while any POSTGRES_* variables already present in the environment
(e.g. in CI, which spins up its own disposable Postgres service) still take
precedence.

This *must* happen before `api.database` is imported anywhere, since it reads
settings at module import time.

## Isolation

`insert_news_entries` and `insert_news_feed` call `db.commit()` internally,
so tests can't rely on an outer rollback-only transaction for isolation the
way one normally would. Instead, the `db_session` fixture below deletes every
row from `news_entries`, `selected_tags`, and `news_feeds` both before and
after each test, so each test starts and ends with empty tables regardless of
pass/fail/crash. `news_entries` and `selected_tags` are deleted first since
they have foreign keys to `news_feeds`/`tags`.

## Running

  One-time setup:         just test-db-setup
  Only integration tests: uv run pytest tests/integration
  Only unit tests:        uv run pytest tests/unit
  Everything except this: uv run pytest -m "not integration"
  Everything (default):   uv run pytest
"""

import os
from pathlib import Path

os.environ.setdefault("POSTGRES_USER", "kerykes_user")
os.environ.setdefault("POSTGRES_PASSWORD", "kerykes_pass")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("POSTGRES_PORT", "5433")
os.environ.setdefault("POSTGRES_DB", "kerykes_test_db")
os.environ.setdefault("ADMIN_API_KEY", "test-admin-api-key")
os.environ.setdefault("REDIS_URL", "redis://localhost:6380/0")
os.environ.setdefault("TOKEN_SECRET", "test-token-secret")
os.environ.setdefault("RESEND_API_KEY", "test-resend-key")
os.environ.setdefault("ENABLE_TEST_ENDPOINTS", "true")

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import SessionLocal
from infrastructure.models.briefing import StoryText
from infrastructure.models.news import (
    Entity,
    NewsEntryModel,
    NewsFeed,
    NewsGroup,
    NewsSource,
    Region,
    Story,
    StoryUpdate,
    Tag,
    TagCategory,
    alliance_memberships,
    news_entry_entities,
    news_entry_regions,
    news_entry_tags,
    news_group_entries,
)
from infrastructure.models.user import (
    Bookmark,
    ReaderEvent,
    selected_regions,
    selected_tags,
)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Auto-tag every test collected under tests/integration with `integration`.

    Keeps the marker discoverable (`pytest --markers`, `-m "not integration"`)
    without requiring every test module to remember `pytestmark`. This hook is
    session-wide once loaded, so it must only mark items actually under this
    conftest's own directory -- otherwise a full-suite run (which also
    collects tests/unit) would tag every test as `integration`, breaking
    `-m "not integration"`.
    """
    integration_dir = Path(__file__).parent
    for item in items:
        if integration_dir in item.path.parents:
            item.add_marker(pytest.mark.integration)


@pytest.fixture
async def db_session() -> AsyncSession:
    """A real AsyncSession bound to the live test Postgres instance.

    Clears `story_texts`, `news_entry_tags`, `news_entry_entities`,
    `news_entry_regions`, `bookmarks`, `reader_events`,
    `news_group_entries`, `news_entries`,
    `selected_tags`, `selected_regions`, `news_groups`, `story_updates`,
    `stories`, `tags`,
    `alliance_memberships`, `regions`,
    `entities`, `news_feeds`, `news_sources`, and `tag_categories` before
    and after the test so tests never see rows left over from a previous
    run and never leave rows behind for the next one. Association tables
    are cleared before the tables they reference; `news_groups` before
    `tags` since it has a foreign key to it, and `news_sources` after
    `news_feeds` since it has the new foreign key to it.
    """
    async with SessionLocal() as session:
        await session.execute(delete(StoryText))
        await session.execute(delete(news_entry_tags))
        await session.execute(delete(news_entry_entities))
        await session.execute(delete(news_entry_regions))
        await session.execute(delete(Bookmark))
        await session.execute(delete(ReaderEvent))
        await session.execute(delete(news_group_entries))
        await session.execute(delete(NewsEntryModel))
        await session.execute(delete(selected_tags))
        await session.execute(delete(selected_regions))
        await session.execute(delete(NewsGroup))
        await session.execute(delete(StoryUpdate))
        await session.execute(delete(Story))
        await session.execute(delete(Tag))
        await session.execute(delete(alliance_memberships))
        await session.execute(delete(Region))
        await session.execute(delete(Entity))
        await session.execute(delete(NewsFeed))
        await session.execute(delete(NewsSource))
        await session.execute(delete(TagCategory))
        await session.commit()
        try:
            yield session
        finally:
            await session.rollback()
            await session.execute(delete(StoryText))
            await session.execute(delete(news_entry_tags))
            await session.execute(delete(news_entry_entities))
            await session.execute(delete(news_entry_regions))
            await session.execute(delete(Bookmark))
            await session.execute(delete(ReaderEvent))
            await session.execute(delete(news_group_entries))
            await session.execute(delete(NewsEntryModel))
            await session.execute(delete(selected_tags))
            await session.execute(delete(selected_regions))
            await session.execute(delete(NewsGroup))
            await session.execute(delete(StoryUpdate))
            await session.execute(delete(Story))
            await session.execute(delete(Tag))
            await session.execute(delete(alliance_memberships))
            await session.execute(delete(Region))
            await session.execute(delete(Entity))
            await session.execute(delete(NewsFeed))
            await session.execute(delete(NewsSource))
            await session.execute(delete(TagCategory))
            await session.commit()
