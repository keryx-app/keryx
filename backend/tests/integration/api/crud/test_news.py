"""Integration tests for `insert_news_entries`, `count_news_entries_by_tag_ids`,
and `select_news_entries_by_tag_ids` (api/crud/news.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so that the unique-constraint conflict
behavior enforced by migration `089d733b5ba3` (unique `news_entries.external_id`)
-- and, for the count/select-by-source-ids functions, the actual tag-membership
filtering, `ORDER BY date DESC`, and `LIMIT`/`OFFSET` behavior -- is
exercised for real, rather than assumed via a mock.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from api.crud.news import (
    NewsItem,
    count_news_entries_by_classification_status,
    count_news_entries_by_tag_ids,
    count_news_entries_filtered,
    insert_news_entries,
    insert_news_source,
    select_news_entries_by_ids,
    select_news_entries_by_tag_ids,
    select_news_entries_filtered,
    select_news_entry_ids_by_external_ids,
    select_news_source_stats,
    set_news_entries_classification_status,
)
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from infrastructure.models.news import ClassificationStatus, FeedType, NewsEntryModel


def make_news_item(
    external_id: str,
    title: str = "A News Title",
    pub_date: datetime = datetime(2024, 1, 1, 10, 0, 0, tzinfo=UTC),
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
            make_news_item(
                "ext-oldest", pub_date=datetime(2024, 1, 1, 10, 0, 0, tzinfo=UTC)
            ),
            make_news_item(
                "ext-newest", pub_date=datetime(2024, 1, 3, 10, 0, 0, tzinfo=UTC)
            ),
            make_news_item(
                "ext-middle", pub_date=datetime(2024, 1, 2, 10, 0, 0, tzinfo=UTC)
            ),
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
            make_news_item(
                "ext-oldest", pub_date=datetime(2024, 1, 1, 10, 0, 0, tzinfo=UTC)
            ),
            make_news_item(
                "ext-newest", pub_date=datetime(2024, 1, 3, 10, 0, 0, tzinfo=UTC)
            ),
            make_news_item(
                "ext-middle", pub_date=datetime(2024, 1, 2, 10, 0, 0, tzinfo=UTC)
            ),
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


async def test_set_news_entries_classification_status_updates_all_given_ids(
    db_session, source_id
):
    await insert_news_entries(
        [make_news_item("ext-1"), make_news_item("ext-2"), make_news_item("ext-3")],
        source_id,
        db_session,
    )
    rows = await fetch_all(db_session)
    target_ids = [row.id for row in rows if row.external_id in ("ext-1", "ext-2")]
    other_id = next(row.id for row in rows if row.external_id == "ext-3")

    await set_news_entries_classification_status(
        target_ids, ClassificationStatus.CLASSIFIED, "claude-haiku-4-5", db_session
    )

    updated = {row.id: row for row in await fetch_all(db_session)}
    for entry_id in target_ids:
        assert (
            updated[entry_id].classification_status == ClassificationStatus.CLASSIFIED
        )
        assert updated[entry_id].classification_model == "claude-haiku-4-5"
    assert updated[other_id].classification_status == ClassificationStatus.PENDING
    assert updated[other_id].classification_model is None


async def test_set_news_entries_classification_status_with_empty_list_is_a_noop(
    db_session, source_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)

    await set_news_entries_classification_status(
        [], ClassificationStatus.FAILED, "claude-haiku-4-5", db_session
    )

    [unchanged] = await fetch_all(db_session)
    assert unchanged.classification_status == ClassificationStatus.PENDING
    assert unchanged.classification_model is None


async def test_count_news_entries_by_classification_status_filters_by_status_and_date(
    db_session, source_id
):
    await insert_news_entries(
        [
            make_news_item(
                "ext-in-range", pub_date=datetime(2024, 1, 15, 10, 0, 0, tzinfo=UTC)
            ),
            make_news_item(
                "ext-out-of-range",
                pub_date=datetime(2024, 2, 15, 10, 0, 0, tzinfo=UTC),
            ),
        ],
        source_id,
        db_session,
    )
    rows = await fetch_all(db_session)
    in_range_id = next(row.id for row in rows if row.external_id == "ext-in-range")
    out_of_range_id = next(
        row.id for row in rows if row.external_id == "ext-out-of-range"
    )
    await set_news_entries_classification_status(
        [in_range_id, out_of_range_id],
        ClassificationStatus.UNCATEGORIZED,
        "test-model",
        db_session,
    )

    count = await count_news_entries_by_classification_status(
        ClassificationStatus.UNCATEGORIZED,
        datetime(2024, 1, 1, tzinfo=UTC),
        datetime(2024, 1, 31, 23, 59, 59, tzinfo=UTC),
        db_session,
    )

    assert count == 1


async def test_count_news_entries_by_classification_status_excludes_other_statuses(
    db_session, source_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)

    count = await count_news_entries_by_classification_status(
        ClassificationStatus.UNCATEGORIZED,
        datetime(2024, 1, 1, tzinfo=UTC),
        datetime(2024, 1, 31, tzinfo=UTC),
        db_session,
    )

    assert count == 0


async def test_classification_status_defaults_to_pending_on_new_entry(
    db_session, source_id
):
    [created] = await insert_news_entries(
        [make_news_item("ext-1")], source_id, db_session
    )

    [item] = await select_news_entries_by_ids(
        (await select_news_entry_ids_by_external_ids(["ext-1"], db_session)), db_session
    )

    assert item.classification_status == ClassificationStatus.PENDING


async def test_select_news_entries_filtered_by_tag_id(db_session, source_id):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)
    ai = await insert_tag("AI", category.id, db_session)
    await insert_news_entries(
        [make_news_item("ext-football"), make_news_item("ext-ai")],
        source_id,
        db_session,
    )
    entry_ids = await select_news_entry_ids_by_external_ids(
        ["ext-football", "ext-ai"], db_session
    )
    football_id, ai_id = entry_ids
    await set_news_entry_tag(football_id, football.id, db_session)
    await set_news_entry_tag(ai_id, ai.id, db_session)

    total = await count_news_entries_filtered(football.id, None, False, db_session)
    items = await select_news_entries_filtered(
        football.id, None, False, 20, 0, db_session
    )

    assert total == 1
    assert [item.id for item in items] == [football_id]


async def test_select_news_entries_filtered_by_source_id(db_session, source_id):
    other_source = await insert_news_source(
        "AP", "https://example.com/ap.xml", FeedType.RSS, db_session
    )
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)
    await insert_news_entries([make_news_item("ext-2")], other_source.id, db_session)

    total = await count_news_entries_filtered(None, source_id, False, db_session)
    items = await select_news_entries_filtered(
        None, source_id, False, 20, 0, db_session
    )

    assert total == 1
    assert items[0].news_source.id == source_id


async def test_select_news_entries_filtered_uncategorized_only(db_session, source_id):
    await insert_news_entries(
        [make_news_item("ext-pending"), make_news_item("ext-uncategorized")],
        source_id,
        db_session,
    )
    entry_ids = await select_news_entry_ids_by_external_ids(
        ["ext-pending", "ext-uncategorized"], db_session
    )
    _, uncategorized_id = entry_ids
    await set_news_entries_classification_status(
        [uncategorized_id], ClassificationStatus.UNCATEGORIZED, "test-model", db_session
    )

    total = await count_news_entries_filtered(None, None, True, db_session)
    items = await select_news_entries_filtered(None, None, True, 20, 0, db_session)

    assert total == 1
    assert items[0].id == uncategorized_id


async def test_ingested_at_defaults_to_now_on_insert(db_session, source_id):
    before = datetime.now(UTC)

    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)

    rows = await fetch_all(db_session)
    after = datetime.now(UTC)
    [row] = rows
    assert before <= row.ingested_at <= after


async def test_select_news_source_stats_counts_total_and_last_24h(db_session):
    reuters = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    empty_source = await insert_news_source(
        "AP", "https://example.com/ap.xml", FeedType.RSS, db_session
    )
    await insert_news_entries(
        [make_news_item("ext-1"), make_news_item("ext-2")], reuters.id, db_session
    )
    old_entry_id = (await select_news_entry_ids_by_external_ids(["ext-1"], db_session))[
        0
    ]
    await db_session.execute(
        update(NewsEntryModel)
        .where(NewsEntryModel.id == old_entry_id)
        .values(ingested_at=datetime.now(UTC) - timedelta(days=2))
    )
    await db_session.commit()

    stats = await select_news_source_stats(
        datetime.now(UTC) - timedelta(hours=24), db_session
    )

    assert stats[reuters.id].total_ingested == 2
    assert stats[reuters.id].ingested_last_24h == 1
    assert stats[empty_source.id].total_ingested == 0
    assert stats[empty_source.id].ingested_last_24h == 0
