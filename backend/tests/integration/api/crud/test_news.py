"""Integration tests for `insert_news_entries` (api/crud/news.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so that the unique-constraint conflict
behavior enforced by migration `089d733b5ba3` (unique `news_entries.external_id`)
is exercised for real, rather than assumed via a mock.
"""

import pytest
from sqlalchemy import select

from api.crud.news import NewsItem, insert_news_entries, insert_news_source
from infrastructure.models.news import FeedType, NewsEntryModel


def make_news_item(external_id: str, title: str = "A News Title") -> NewsItem:
    return NewsItem(
        title=title,
        link=f"https://example.com/articles/{external_id}",
        pub_date="Mon, 01 Jan 2024 10:00:00 GMT",
        external_id=external_id,
    )


async def fetch_all(db_session) -> list[NewsEntryModel]:
    result = await db_session.execute(select(NewsEntryModel))
    return list(result.scalars().all())


@pytest.fixture
async def source_id(db_session) -> str:
    """A persisted `NewsSource` id, since `news_entries.news_source_id` is not null."""
    source = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    return source.id


async def test_insert_news_entries_persists_new_items_and_returns_them(
    db_session, source_id
):
    items = [make_news_item("ext-1"), make_news_item("ext-2")]

    created = await insert_news_entries(items, source_id, db_session)

    assert created == items

    rows = await fetch_all(db_session)
    assert {row.external_id for row in rows} == {"ext-1", "ext-2"}


async def test_insert_news_entries_skips_item_with_existing_external_id(
    db_session, source_id
):
    existing = make_news_item("ext-dup", title="Original Title")
    await insert_news_entries([existing], source_id, db_session)

    duplicate = make_news_item("ext-dup", title="Attempted Overwrite Title")
    created = await insert_news_entries([duplicate], source_id, db_session)

    assert created == []

    rows = await fetch_all(db_session)
    assert len(rows) == 1
    assert rows[0].external_id == "ext-dup"
    assert rows[0].title == "Original Title"


async def test_insert_news_entries_with_mixed_new_and_existing_returns_only_new(
    db_session, source_id
):
    existing = make_news_item("ext-existing")
    await insert_news_entries([existing], source_id, db_session)

    new_item = make_news_item("ext-new")
    mixed_batch = [
        make_news_item("ext-existing", title="Should Not Overwrite"),
        new_item,
    ]

    created = await insert_news_entries(mixed_batch, source_id, db_session)

    assert created == [new_item]

    rows = await fetch_all(db_session)
    assert {row.external_id for row in rows} == {"ext-existing", "ext-new"}
    existing_row = next(row for row in rows if row.external_id == "ext-existing")
    assert existing_row.title == "A News Title"


async def test_insert_news_entries_with_empty_list_returns_empty_list(
    db_session, source_id
):
    created = await insert_news_entries([], source_id, db_session)

    assert created == []

    rows = await fetch_all(db_session)
    assert rows == []
