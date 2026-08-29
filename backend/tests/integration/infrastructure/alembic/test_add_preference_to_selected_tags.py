"""Integration test for the `preference` column added to `selected_tags`
(see infrastructure/alembic/versions/711c1e4a509d_add_preference_to_selected_tags.py).

Runs against the real test Postgres database (see tests/integration/conftest.py).
"""

import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import delete, text

from infrastructure.models.user import User

_DOWN_REVISION = "e4a1f8c2b6d3"  # revision immediately before this migration


def _alembic_config() -> Config:
    """Builds the Alembic config without loading alembic.ini as a file -- see
    the identical helper in test_add_classification_status_to_news_entries.py
    for why (avoids fileConfig() disabling unrelated loggers)."""
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _make_user(db_session, email: str) -> uuid.UUID:
    user = User(
        email=email,
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user.id


async def test_migration_drops_every_existing_selected_tags_row(db_session):
    """A row in the pre-migration `selected_tags` meant "subscribed". The spec
    collapses every user to all-`normal`, and `normal` is stored as the
    absence of a row, so the migration must leave `selected_tags` empty.

    NOTE: if this test fails between the downgrade and the final upgrade in the
    `finally` block, the test DB is left without the `preference` column, which
    breaks every later test until `alembic upgrade head` is re-run.
    """
    category_id = str(uuid.uuid4())
    tag_id = str(uuid.uuid4())
    # Unique email + explicit teardown below: the shared `db_session` fixture
    # clears tags/categories/news tables but not `users`, so a persisted user
    # would otherwise leak into later tests (and collide on re-run).
    email = f"legacy-subscriber-{uuid.uuid4()}@example.com"
    user_id = await _make_user(db_session, email)
    await db_session.execute(
        text("INSERT INTO tag_categories (id, name) VALUES (:id, 'Sports')"),
        {"id": category_id},
    )
    await db_session.execute(
        text(
            "INSERT INTO tags (id, title, category_id) VALUES (:id, 'Football', :cat)"
        ),
        {"id": tag_id, "cat": category_id},
    )
    await db_session.execute(
        text("INSERT INTO selected_tags (tag_id, user_id) VALUES (:tag, :user)"),
        {"tag": tag_id, "user": user_id},
    )
    await db_session.commit()

    config = _alembic_config()
    command.downgrade(config, _DOWN_REVISION)
    try:
        command.upgrade(config, "head")

        remaining = await db_session.execute(text("SELECT count(*) FROM selected_tags"))
        assert remaining.scalar_one() == 0

        # The new column exists and accepts the enum values.
        await db_session.execute(
            text(
                "INSERT INTO selected_tags (tag_id, user_id, preference) "
                "VALUES (:tag, :user, 'muted')"
            ),
            {"tag": tag_id, "user": user_id},
        )
        await db_session.commit()
        pref = await db_session.execute(
            text("SELECT preference FROM selected_tags WHERE tag_id = :tag"),
            {"tag": tag_id},
        )
        assert pref.scalar_one() == "muted"
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
        await db_session.execute(
            text("DELETE FROM selected_tags WHERE user_id = :user"),
            {"user": user_id},
        )
        await db_session.execute(delete(User).where(User.id == user_id))
        await db_session.commit()
