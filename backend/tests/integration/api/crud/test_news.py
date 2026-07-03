"""Integration tests for `create_news_items` (api/crud/news.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so that the unique-constraint conflict
behavior enforced by migration `089d733b5ba3` (unique `news_entries.external_id`)
is exercised for real, rather than assumed via a mock.
"""

from sqlalchemy import select

from api.crud.news import NewsItem, create_news_items
from infrastructure.models.news import NewsEntryModel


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


async def test_create_news_items_persists_new_items_and_returns_them(db_session):
    items = [make_news_item("ext-1"), make_news_item("ext-2")]

    created = await create_news_items(items, db_session)

    assert created == items

    rows = await fetch_all(db_session)
    assert {row.external_id for row in rows} == {"ext-1", "ext-2"}


async def test_create_news_items_skips_item_with_existing_external_id(db_session):
    existing = make_news_item("ext-dup", title="Original Title")
    await create_news_items([existing], db_session)

    duplicate = make_news_item("ext-dup", title="Attempted Overwrite Title")
    created = await create_news_items([duplicate], db_session)

    assert created == []

    rows = await fetch_all(db_session)
    assert len(rows) == 1
    assert rows[0].external_id == "ext-dup"
    assert rows[0].title == "Original Title"


async def test_create_news_items_with_mixed_new_and_existing_returns_only_new(
    db_session,
):
    existing = make_news_item("ext-existing")
    await create_news_items([existing], db_session)

    new_item = make_news_item("ext-new")
    mixed_batch = [
        make_news_item("ext-existing", title="Should Not Overwrite"),
        new_item,
    ]

    created = await create_news_items(mixed_batch, db_session)

    assert created == [new_item]

    rows = await fetch_all(db_session)
    assert {row.external_id for row in rows} == {"ext-existing", "ext-new"}
    existing_row = next(row for row in rows if row.external_id == "ext-existing")
    assert existing_row.title == "A News Title"


async def test_create_news_items_with_empty_list_returns_empty_list(db_session):
    created = await create_news_items([], db_session)

    assert created == []

    rows = await fetch_all(db_session)
    assert rows == []
