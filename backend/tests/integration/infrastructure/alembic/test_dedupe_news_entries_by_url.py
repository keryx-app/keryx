"""Integration test for the url-dedup migration
(infrastructure/alembic/versions/e1ae89d33414_dedupe_news_entries_by_url.py).

Runs against the real test Postgres (see tests/integration/conftest.py).
Simulates the pre-migration state -- several rows that are really one
article (same <link>, guid bumped each re-publish) but slipped past the
old guid-only unique constraint -- then upgrades and asserts the group is
merged to a single row with its votes, tags and entities preserved.
"""

import uuid
from datetime import UTC, datetime

from alembic import command
from alembic.config import Config
from fastapi_users.password import PasswordHelper
from sqlalchemy import text

from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from infrastructure.models.news import FeedType
from infrastructure.models.user import User

_DOWN_REVISION = "af38c76ca583"  # revision immediately before this migration
_THIS_REVISION = "e1ae89d33414"  # this migration


def _alembic_config() -> Config:
    """See the identical helper in
    test_add_classification_status_to_news_entries.py for why this builds
    Config() by hand instead of loading alembic.ini."""
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _insert_raw_entry(
    db_session, *, feed_id, url, external_id, title, ingested_at
) -> str:
    """Inserts directly against the pre-migration schema -- called only
    while downgraded past this ticket's news_sources->news_feeds rename
    (which sits after this migration in the chain), so the column here is
    still `news_source_id`, not the current `news_feed_id`."""
    entry_id = str(uuid.uuid4())
    await db_session.execute(
        text(
            """
            INSERT INTO news_entries
                (id, title, url, date, ingested_at, external_id,
                 news_source_id, classification_status)
            VALUES
                (:id, :title, :url, :date, :ingested_at, :external_id,
                 :feed_id, 'pending')
            """
        ),
        {
            "id": entry_id,
            "title": title,
            "url": url,
            "date": datetime(2024, 1, 1, tzinfo=UTC),
            "ingested_at": ingested_at,
            "external_id": external_id,
            "feed_id": feed_id,
        },
    )
    await db_session.commit()
    return entry_id


async def test_migration_merges_existing_duplicate_group(db_session):
    """Three rows for one BBC article (same <link>, guid bumped each
    re-publish). After the migration only the earliest-ingested row
    survives. It keeps its OWN tag (an entry carries at most one), gains
    the union of the group's entities, and ends up with one vote per user.

    The duplicate rows can only be inserted while the pre-migration
    schema is in place, so this downgrades *first*, seeds the duplicates,
    then upgrades to run the merge.

    NOTE: if this test fails between the downgrade and the final
    upgrade-to-head, the test DB is left a revision behind and later
    tests break. Recover with `uv run alembic upgrade head`.
    """
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "BBC Sport",
        "https://feeds.bbci.co.uk/sport/rss.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    url = "https://www.bbc.co.uk/sport/football/articles/xyz"

    # Created before the downgrade: the ORM `User` model maps columns added by
    # migrations after `_DOWN_REVISION`, so an ORM insert only works at head.
    user = User(
        email="voter@example.com",
        hashed_password=PasswordHelper().hash("pw"),
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    user_id = str(user.id)
    # End the transaction the refresh opened so it isn't holding a read lock on
    # `users` when the downgrade below runs `ALTER TABLE users`.
    await db_session.commit()

    config = _alembic_config()
    command.downgrade(config, _DOWN_REVISION)
    try:
        first_id = await _insert_raw_entry(
            db_session,
            feed_id=source.id,
            url=url,
            external_id=f"{url}#0",
            title="First version",
            ingested_at=datetime(2024, 1, 1, 8, 0, tzinfo=UTC),
        )
        second_id = await _insert_raw_entry(
            db_session,
            feed_id=source.id,
            url=url,
            external_id=f"{url}#1",
            title="Second version",
            ingested_at=datetime(2024, 1, 1, 12, 0, tzinfo=UTC),
        )
        third_id = await _insert_raw_entry(
            db_session,
            feed_id=source.id,
            url=url,
            external_id=f"{url}#2",
            title="Third version",
            ingested_at=datetime(2024, 1, 1, 18, 0, tzinfo=UTC),
        )

        # tag_a on the survivor (1st row), a different tag_b on the 3rd, an
        # entity on the 2nd. The survivor must keep tag_a and NOT gain tag_b.
        cat_id, tag_a, tag_b, entity_id = (str(uuid.uuid4()) for _ in range(4))
        await db_session.execute(
            text("INSERT INTO tag_categories (id, name) VALUES (:i, 'Sport')"),
            {"i": cat_id},
        )
        await db_session.execute(
            text(
                "INSERT INTO tags (id, title, category_id) VALUES "
                "(:a, 'Football', :c), (:b, 'Transfers', :c)"
            ),
            {"a": tag_a, "b": tag_b, "c": cat_id},
        )
        await db_session.execute(
            text("INSERT INTO entities (id, name) VALUES (:i, 'Chelsea')"),
            {"i": entity_id},
        )
        await db_session.execute(
            text(
                "INSERT INTO news_entry_tags (news_entry_id, tag_id) VALUES "
                "(:first, :a), (:third, :b)"
            ),
            {"first": first_id, "third": third_id, "a": tag_a, "b": tag_b},
        )
        await db_session.execute(
            text(
                "INSERT INTO news_entry_entities (news_entry_id, entity_id) "
                "VALUES (:second, :e)"
            ),
            {"second": second_id, "e": entity_id},
        )

        # One user votes on the 1st AND the 2nd row (the exact case the
        # merge de-conflicts against uq_votes_user_id_news_entry_id).
        await db_session.execute(
            text(
                "INSERT INTO votes (id, user_id, news_entry_id, vote_type) "
                "VALUES (:v1, :u, :first, 'upvote'), (:v2, :u, :second, 'downvote')"
            ),
            {
                "v1": str(uuid.uuid4()),
                "v2": str(uuid.uuid4()),
                "u": user_id,
                "first": first_id,
                "second": second_id,
            },
        )
        await db_session.commit()

        command.upgrade(config, _THIS_REVISION)

        surviving = (
            await db_session.execute(text("SELECT id FROM news_entries"))
        ).fetchall()
        assert {row.id for row in surviving} == {first_id}  # earliest ingested_at
        assert second_id != first_id and third_id != first_id
        survivor_id = surviving[0].id

        tags = (
            (
                await db_session.execute(
                    text("SELECT tag_id FROM news_entry_tags WHERE news_entry_id = :i"),
                    {"i": survivor_id},
                )
            )
            .scalars()
            .all()
        )
        assert set(tags) == {tag_a}

        entities = (
            (
                await db_session.execute(
                    text(
                        "SELECT entity_id FROM news_entry_entities "
                        "WHERE news_entry_id = :i"
                    ),
                    {"i": survivor_id},
                )
            )
            .scalars()
            .all()
        )
        assert entities == [entity_id]

        votes = (
            await db_session.execute(text("SELECT news_entry_id FROM votes"))
        ).fetchall()
        assert len(votes) == 1
        assert votes[0].news_entry_id == survivor_id
    finally:
        await db_session.rollback()  # release the read lock before DDL
        command.upgrade(config, "head")  # drops `votes` along with its rows
        await db_session.execute(text("DELETE FROM users"))
        await db_session.commit()


async def test_migration_untagged_survivor_adopts_newest_tagged_loser(db_session):
    """When the earliest-ingested row was never tagged (classification
    failed / lagged), the survivor adopts a single tag from the
    most-recently-ingested loser that has one -- so a genuinely
    duplicated article does not vanish from tag-filtered feeds.
    """
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "BBC Sport",
        "https://feeds.bbci.co.uk/sport/rss.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    url = "https://www.bbc.co.uk/sport/football/articles/adopt"

    config = _alembic_config()
    command.downgrade(config, _DOWN_REVISION)
    try:
        survivor_id = await _insert_raw_entry(
            db_session,
            feed_id=source.id,
            url=url,
            external_id=f"{url}#0",
            title="Untagged survivor",
            ingested_at=datetime(2024, 1, 1, 8, 0, tzinfo=UTC),
        )
        old_loser_id = await _insert_raw_entry(
            db_session,
            feed_id=source.id,
            url=url,
            external_id=f"{url}#1",
            title="Older tagged loser",
            ingested_at=datetime(2024, 1, 1, 12, 0, tzinfo=UTC),
        )
        new_loser_id = await _insert_raw_entry(
            db_session,
            feed_id=source.id,
            url=url,
            external_id=f"{url}#2",
            title="Newer tagged loser",
            ingested_at=datetime(2024, 1, 1, 18, 0, tzinfo=UTC),
        )

        cat_id, tag_old, tag_new = (str(uuid.uuid4()) for _ in range(3))
        await db_session.execute(
            text("INSERT INTO tag_categories (id, name) VALUES (:i, 'Sport')"),
            {"i": cat_id},
        )
        await db_session.execute(
            text(
                "INSERT INTO tags (id, title, category_id) VALUES "
                "(:o, 'Football', :c), (:n, 'Transfers', :c)"
            ),
            {"o": tag_old, "n": tag_new, "c": cat_id},
        )
        await db_session.execute(
            text(
                "INSERT INTO news_entry_tags (news_entry_id, tag_id) VALUES "
                "(:old_loser, :o), (:new_loser, :n)"
            ),
            {
                "old_loser": old_loser_id,
                "new_loser": new_loser_id,
                "o": tag_old,
                "n": tag_new,
            },
        )
        await db_session.commit()

        command.upgrade(config, "head")

        surviving = (
            await db_session.execute(text("SELECT id FROM news_entries"))
        ).fetchall()
        assert {row.id for row in surviving} == {survivor_id}

        tags = (
            (
                await db_session.execute(
                    text("SELECT tag_id FROM news_entry_tags WHERE news_entry_id = :i"),
                    {"i": survivor_id},
                )
            )
            .scalars()
            .all()
        )
        assert tags == [tag_new]  # newest tagged loser wins
    finally:
        command.upgrade(config, "head")
