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
`localhost:5433` with `kerykes_user` / `kerykes_pass` / `kerykes_db`. Those
values are set here via `os.environ.setdefault` so `uv run pytest
tests/integration` works out of the box against `docker compose up -d
postgres` (with migrations applied: `uv run alembic upgrade head`), while any
POSTGRES_* variables already present in the environment (e.g. in CI) still
take precedence.

This *must* happen before `api.database` is imported anywhere, since it reads
settings at module import time.

## Isolation

`insert_news_entries` calls `db.commit()` internally, so tests can't rely on an
outer rollback-only transaction for isolation the way one normally would.
Instead, the `db_session` fixture below deletes every row from
`news_entries` both before and after each test, so each test starts and ends
with an empty table regardless of pass/fail/crash.

## Running

  Only integration tests: uv run pytest tests/integration
  Only unit tests:        uv run pytest tests/unit
  Everything except this: uv run pytest -m "not integration"
  Everything (default):   uv run pytest
"""

import os

os.environ.setdefault("POSTGRES_USER", "kerykes_user")
os.environ.setdefault("POSTGRES_PASSWORD", "kerykes_pass")
os.environ.setdefault("POSTGRES_HOST", "localhost")
os.environ.setdefault("POSTGRES_PORT", "5433")
os.environ.setdefault("POSTGRES_DB", "kerykes_db")

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from api.database import SessionLocal
from infrastructure.models.news import NewsEntryModel


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Auto-tag every test collected under tests/integration with `integration`.

    Keeps the marker discoverable (`pytest --markers`, `-m "not integration"`)
    without requiring every test module to remember `pytestmark`.
    """
    for item in items:
        item.add_marker(pytest.mark.integration)


@pytest.fixture
async def db_session() -> AsyncSession:
    """A real AsyncSession bound to the live test Postgres instance.

    Clears `news_entries` before and after the test so tests never see rows
    left over from a previous run and never leave rows behind for the next
    one.
    """
    async with SessionLocal() as session:
        await session.execute(delete(NewsEntryModel))
        await session.commit()
        try:
            yield session
        finally:
            await session.rollback()
            await session.execute(delete(NewsEntryModel))
            await session.commit()
