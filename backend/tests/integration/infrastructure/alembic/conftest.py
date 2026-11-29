"""Fixtures shared by the migration tests."""

import pytest

from api.platform.database import engine


@pytest.fixture(autouse=True)
async def dispose_engine_pool_after_migration_test():
    """Drops pooled connections once each migration test finishes.

    These tests downgrade and upgrade the schema, which drops and recreates
    enum types. psycopg auto-prepares statements after a few executions, so a
    pooled connection can keep a prepared statement that points at an old type
    OID ("cache lookup failed for type"). Disposing the pool means no
    connection carries that state into the next test. As an autouse fixture it
    is set up first, so it is torn down after `db_session` has released its
    connection."""
    yield
    await engine.dispose()
