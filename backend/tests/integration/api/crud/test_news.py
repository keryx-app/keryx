"""Integration tests for `insert_news_entries`, `count_news_entries_by_source_ids`,
and `select_news_entries_by_source_ids` (api/crud/news.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so that the unique-constraint conflict
behavior enforced by migration `089d733b5ba3` (unique `news_entries.external_id`)
-- and, for the count/select-by-source-ids functions, the actual `WHERE ...
IN (...)` filtering, `ORDER BY date DESC`, and `LIMIT`/`OFFSET` behavior -- is
exercised for real, rather than assumed via a mock.
"""

import pytest
from sqlalchemy import select

from api.crud.news import (
    NewsItem,
    count_news_entries_by_source_ids,
    count_news_entries_by_tag_ids,
    insert_news_entries,
    insert_news_source,
    select_news_entries_by_ids,
    select_news_entries_by_source_ids,
    select_news_entries_by_tag_ids,
    select_news_entry_ids_by_external_ids,
)
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from infrastructure.models.news import FeedType, NewsEntryModel


def make_news_item(
    external_id: str,
    title: str = "A News Title",
    pub_date: str = "Mon, 01 Jan 2024 10:00:00 GMT",
) -> NewsItem:
    return NewsItem(
        title=title,
        link=f"https://example.com/articles/{external_id}",
        pub_date=pub_date,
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


@pytest.fixture
async def other_source_id(db_session) -> str:
    """A second persisted `NewsSource` id, distinct from `source_id`, so tests can
    assert that entries belonging to a source are excluded when it's not in the
    requested `source_ids`."""
    source = await insert_news_source(
        "AP", "https://example.com/ap.xml", FeedType.RSS, db_session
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


async def test_count_news_entries_by_source_ids_with_empty_source_ids_returns_zero(
    db_session, source_id
):
    """The empty-list short circuit must apply regardless of how many entries
    exist overall, since an empty `source_ids` means the caller has no
    subscriptions to count against."""
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)

    total = await count_news_entries_by_source_ids([], db_session)

    assert total == 0


async def test_count_news_entries_by_source_ids_counts_only_matching_sources(
    db_session, source_id, other_source_id
):
    await insert_news_entries(
        [make_news_item("ext-1"), make_news_item("ext-2")], source_id, db_session
    )
    await insert_news_entries([make_news_item("ext-3")], other_source_id, db_session)

    assert await count_news_entries_by_source_ids([source_id], db_session) == 2
    assert await count_news_entries_by_source_ids([other_source_id], db_session) == 1
    assert (
        await count_news_entries_by_source_ids([source_id, other_source_id], db_session)
        == 3
    )
    assert await count_news_entries_by_source_ids(["does-not-exist"], db_session) == 0


async def test_select_news_entries_by_source_ids_with_empty_source_ids_returns_empty(
    db_session, source_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)

    items = await select_news_entries_by_source_ids([], 20, 0, db_session)

    assert items == []


async def test_select_news_entries_by_source_ids_excludes_entries_from_other_sources(
    db_session, source_id, other_source_id
):
    await insert_news_entries([make_news_item("ext-mine")], source_id, db_session)
    await insert_news_entries(
        [make_news_item("ext-not-mine")], other_source_id, db_session
    )

    items = await select_news_entries_by_source_ids([source_id], 20, 0, db_session)

    assert [item.external_id for item in items] == ["ext-mine"]
    assert items[0].news_source.id == source_id


async def test_select_news_entries_by_source_ids_maps_fields_from_the_row(
    db_session, source_id
):
    await insert_news_entries(
        [make_news_item("ext-1", title="Breaking News")], source_id, db_session
    )

    [item] = await select_news_entries_by_source_ids([source_id], 20, 0, db_session)

    assert item.id
    assert item.title == "Breaking News"
    assert item.url == "https://example.com/articles/ext-1"
    assert item.external_id == "ext-1"
    assert item.news_source.id == source_id
    assert item.news_source.name == "Reuters"
    assert item.news_source.feed_url == "https://example.com/reuters.xml"
    assert item.date.year == 2024


async def test_select_news_entries_by_source_ids_includes_tag_and_category_when_tagged(
    db_session, source_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)
    [entry] = await fetch_all(db_session)
    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("Football", category.id, db_session)
    await set_news_entry_tag(entry.id, tag.id, db_session)

    [item] = await select_news_entries_by_source_ids([source_id], 20, 0, db_session)

    assert item.tag is not None
    assert item.tag.id == tag.id
    assert item.tag.title == "Football"
    assert item.tag.category.id == category.id
    assert item.tag.category.name == "Sports"


async def test_select_news_entries_by_source_ids_returns_none_tag_when_untagged(
    db_session, source_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)

    [item] = await select_news_entries_by_source_ids([source_id], 20, 0, db_session)

    assert item.tag is None


async def test_select_news_entries_by_source_ids_orders_by_date_descending(
    db_session, source_id
):
    await insert_news_entries(
        [
            make_news_item("ext-oldest", pub_date="Mon, 01 Jan 2024 10:00:00 GMT"),
            make_news_item("ext-newest", pub_date="Wed, 03 Jan 2024 10:00:00 GMT"),
            make_news_item("ext-middle", pub_date="Tue, 02 Jan 2024 10:00:00 GMT"),
        ],
        source_id,
        db_session,
    )

    items = await select_news_entries_by_source_ids([source_id], 20, 0, db_session)

    assert [item.external_id for item in items] == [
        "ext-newest",
        "ext-middle",
        "ext-oldest",
    ]


async def test_select_news_entries_by_source_ids_applies_limit_and_offset(
    db_session, source_id
):
    await insert_news_entries(
        [
            make_news_item("ext-oldest", pub_date="Mon, 01 Jan 2024 10:00:00 GMT"),
            make_news_item("ext-newest", pub_date="Wed, 03 Jan 2024 10:00:00 GMT"),
            make_news_item("ext-middle", pub_date="Tue, 02 Jan 2024 10:00:00 GMT"),
        ],
        source_id,
        db_session,
    )

    first_page = await select_news_entries_by_source_ids([source_id], 1, 0, db_session)
    second_page = await select_news_entries_by_source_ids([source_id], 1, 1, db_session)
    third_page = await select_news_entries_by_source_ids([source_id], 1, 2, db_session)
    past_the_end = await select_news_entries_by_source_ids(
        [source_id], 1, 3, db_session
    )

    assert [item.external_id for item in first_page] == ["ext-newest"]
    assert [item.external_id for item in second_page] == ["ext-middle"]
    assert [item.external_id for item in third_page] == ["ext-oldest"]
    assert past_the_end == []


async def test_select_news_entries_by_ids_returns_only_matching_entries(
    db_session, source_id
):
    await insert_news_entries(
        [
            make_news_item("ext-1", title="First"),
            make_news_item("ext-2", title="Second"),
        ],
        source_id,
        db_session,
    )
    rows = await fetch_all(db_session)
    first_id = next(row.id for row in rows if row.external_id == "ext-1")

    result = await select_news_entries_by_ids([first_id], db_session)

    assert [entry.id for entry in result] == [first_id]
    assert result[0].title == "First"


async def test_select_news_entries_by_ids_includes_tag_and_category_when_tagged(
    db_session, source_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)
    [entry] = await fetch_all(db_session)
    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("Football", category.id, db_session)
    await set_news_entry_tag(entry.id, tag.id, db_session)

    [item] = await select_news_entries_by_ids([entry.id], db_session)

    assert item.tag is not None
    assert item.tag.title == "Football"
    assert item.tag.category.name == "Sports"


async def test_select_news_entries_by_ids_returns_none_tag_when_untagged(
    db_session, source_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)
    [entry] = await fetch_all(db_session)

    [item] = await select_news_entries_by_ids([entry.id], db_session)

    assert item.tag is None


async def test_select_news_entries_by_ids_with_empty_list_returns_empty_list(
    db_session, source_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)

    result = await select_news_entries_by_ids([], db_session)

    assert result == []


async def test_select_news_entry_ids_by_external_ids_returns_matching_ids(
    db_session, source_id
):
    await insert_news_entries(
        [make_news_item("ext-1"), make_news_item("ext-2")], source_id, db_session
    )
    rows = await fetch_all(db_session)
    expected_id = next(row.id for row in rows if row.external_id == "ext-1")

    result = await select_news_entry_ids_by_external_ids(["ext-1"], db_session)

    assert result == [expected_id]


async def test_select_news_entry_ids_by_external_ids_with_empty_list_returns_empty_list(
    db_session, source_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)

    result = await select_news_entry_ids_by_external_ids([], db_session)

    assert result == []


@pytest.fixture
async def football_tag_id(db_session) -> str:
    """A persisted `Tag` id (under a "Sports" category) that a test can
    filter news entries by."""
    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("Football", category.id, db_session)
    return tag.id


@pytest.fixture
async def ai_tag_id(db_session) -> str:
    """A second persisted `Tag` id (under a "Technology" category), distinct
    from `football_tag_id`, so tests can assert that entries tagged with a
    tag that's not in the requested `tag_ids` are excluded."""
    category = await insert_tag_category("Technology", db_session)
    tag = await insert_tag("AI", category.id, db_session)
    return tag.id


async def tag_entry(external_id: str, tag_id: str, db_session) -> None:
    """Looks up the persisted entry with the given `external_id` and assigns
    `tag_id` to it via `set_news_entry_tag`."""
    rows = await fetch_all(db_session)
    entry = next(row for row in rows if row.external_id == external_id)
    await set_news_entry_tag(entry.id, tag_id, db_session)


async def test_count_news_entries_by_tag_ids_with_empty_tag_ids_returns_zero(
    db_session, source_id, football_tag_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)
    await tag_entry("ext-1", football_tag_id, db_session)

    total = await count_news_entries_by_tag_ids([], db_session)

    assert total == 0


async def test_count_news_entries_by_tag_ids_counts_only_matching_tags(
    db_session, source_id, football_tag_id, ai_tag_id
):
    await insert_news_entries(
        [make_news_item("ext-1"), make_news_item("ext-2")], source_id, db_session
    )
    await insert_news_entries([make_news_item("ext-3")], source_id, db_session)
    await tag_entry("ext-1", football_tag_id, db_session)
    await tag_entry("ext-2", football_tag_id, db_session)
    await tag_entry("ext-3", ai_tag_id, db_session)

    assert await count_news_entries_by_tag_ids([football_tag_id], db_session) == 2
    assert await count_news_entries_by_tag_ids([ai_tag_id], db_session) == 1
    assert (
        await count_news_entries_by_tag_ids([football_tag_id, ai_tag_id], db_session)
        == 3
    )
    assert await count_news_entries_by_tag_ids(["does-not-exist"], db_session) == 0


async def test_count_news_entries_by_tag_ids_excludes_untagged_entries(
    db_session, source_id, football_tag_id
):
    await insert_news_entries([make_news_item("ext-untagged")], source_id, db_session)

    assert await count_news_entries_by_tag_ids([football_tag_id], db_session) == 0


async def test_select_news_entries_by_tag_ids_with_empty_tag_ids_returns_empty(
    db_session, source_id, football_tag_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)
    await tag_entry("ext-1", football_tag_id, db_session)

    items = await select_news_entries_by_tag_ids([], 20, 0, db_session)

    assert items == []


async def test_select_news_entries_by_tag_ids_excludes_entries_with_other_tags(
    db_session, source_id, football_tag_id, ai_tag_id
):
    await insert_news_entries(
        [make_news_item("ext-mine"), make_news_item("ext-not-mine")],
        source_id,
        db_session,
    )
    await tag_entry("ext-mine", football_tag_id, db_session)
    await tag_entry("ext-not-mine", ai_tag_id, db_session)

    items = await select_news_entries_by_tag_ids([football_tag_id], 20, 0, db_session)

    assert [item.external_id for item in items] == ["ext-mine"]


async def test_select_news_entries_by_tag_ids_excludes_untagged_entries(
    db_session, source_id, football_tag_id
):
    await insert_news_entries(
        [make_news_item("ext-tagged"), make_news_item("ext-untagged")],
        source_id,
        db_session,
    )
    await tag_entry("ext-tagged", football_tag_id, db_session)

    items = await select_news_entries_by_tag_ids([football_tag_id], 20, 0, db_session)

    assert [item.external_id for item in items] == ["ext-tagged"]


async def test_select_news_entries_by_tag_ids_maps_fields_from_the_row(
    db_session, source_id, football_tag_id
):
    await insert_news_entries(
        [make_news_item("ext-1", title="Breaking News")], source_id, db_session
    )
    await tag_entry("ext-1", football_tag_id, db_session)

    [item] = await select_news_entries_by_tag_ids([football_tag_id], 20, 0, db_session)

    assert item.id
    assert item.title == "Breaking News"
    assert item.url == "https://example.com/articles/ext-1"
    assert item.external_id == "ext-1"
    assert item.news_source.id == source_id
    assert item.news_source.name == "Reuters"
    assert item.news_source.feed_url == "https://example.com/reuters.xml"
    assert item.date.year == 2024


async def test_select_news_entries_by_tag_ids_includes_tag_and_category(
    db_session, source_id, football_tag_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)
    await tag_entry("ext-1", football_tag_id, db_session)

    [item] = await select_news_entries_by_tag_ids([football_tag_id], 20, 0, db_session)

    assert item.tag is not None
    assert item.tag.id == football_tag_id
    assert item.tag.title == "Football"
    assert item.tag.category.name == "Sports"


async def test_select_news_entries_by_tag_ids_orders_by_date_descending(
    db_session, source_id, football_tag_id
):
    await insert_news_entries(
        [
            make_news_item("ext-oldest", pub_date="Mon, 01 Jan 2024 10:00:00 GMT"),
            make_news_item("ext-newest", pub_date="Wed, 03 Jan 2024 10:00:00 GMT"),
            make_news_item("ext-middle", pub_date="Tue, 02 Jan 2024 10:00:00 GMT"),
        ],
        source_id,
        db_session,
    )
    for external_id in ("ext-oldest", "ext-newest", "ext-middle"):
        await tag_entry(external_id, football_tag_id, db_session)

    items = await select_news_entries_by_tag_ids([football_tag_id], 20, 0, db_session)

    assert [item.external_id for item in items] == [
        "ext-newest",
        "ext-middle",
        "ext-oldest",
    ]


async def test_select_news_entries_by_tag_ids_applies_limit_and_offset(
    db_session, source_id, football_tag_id
):
    await insert_news_entries(
        [
            make_news_item("ext-oldest", pub_date="Mon, 01 Jan 2024 10:00:00 GMT"),
            make_news_item("ext-newest", pub_date="Wed, 03 Jan 2024 10:00:00 GMT"),
            make_news_item("ext-middle", pub_date="Tue, 02 Jan 2024 10:00:00 GMT"),
        ],
        source_id,
        db_session,
    )
    for external_id in ("ext-oldest", "ext-newest", "ext-middle"):
        await tag_entry(external_id, football_tag_id, db_session)

    first_page = await select_news_entries_by_tag_ids(
        [football_tag_id], 1, 0, db_session
    )
    second_page = await select_news_entries_by_tag_ids(
        [football_tag_id], 1, 1, db_session
    )
    third_page = await select_news_entries_by_tag_ids(
        [football_tag_id], 1, 2, db_session
    )
    past_the_end = await select_news_entries_by_tag_ids(
        [football_tag_id], 1, 3, db_session
    )

    assert [item.external_id for item in first_page] == ["ext-newest"]
    assert [item.external_id for item in second_page] == ["ext-middle"]
    assert [item.external_id for item in third_page] == ["ext-oldest"]
    assert past_the_end == []
