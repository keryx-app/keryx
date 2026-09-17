"""Integration tests for `insert_news_entries`, `count_news_entries_excluding_tags`,
and `select_news_entries_excluding_tags` (api/crud/news.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so that the upsert-on-conflict behavior
enforced by migration `e1ae89d33414` (unique `news_entries.url`, replacing the
old unique `external_id`) -- and, for the count/select-by-source-ids functions,
the actual tag-membership filtering, `ORDER BY date DESC`, and `LIMIT`/`OFFSET`
behavior -- is exercised for real, rather than assumed via a mock.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from api.crud.news import (
    NewsItem,
    count_news_entries_by_classification_status,
    count_news_entries_excluding_tags,
    count_news_entries_filtered,
    count_news_feed_items,
    insert_news_entries,
    insert_news_source,
    select_news_entries_by_ids,
    select_news_entries_excluding_tags,
    select_news_entries_filtered,
    select_news_entry_ids_by_external_ids,
    select_news_feed_item_ids,
    select_news_source_stats,
    set_news_entries_classification_status,
    set_news_entry_content,
)
from api.crud.news_groups import create_news_group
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
    assert {row.url for row in rows} == {
        "https://example.com/articles/ext-1",
        "https://example.com/articles/ext-2",
    }


async def test_insert_news_entries_republish_updates_existing_row_in_place(
    db_session, source_id
):
    """A re-publish arrives with the same <link> (so the same url) but a
    bumped guid. It must update title/date on the existing row, keep the
    row's id, and NOT be reported as newly inserted.
    """
    original = NewsItem(
        title="Original Title",
        link="https://bbc.co.uk/sport/articles/abc",
        pub_date=datetime(2024, 1, 1, 10, 0, tzinfo=UTC),
        external_id="https://bbc.co.uk/sport/articles/abc#0",
    )
    await insert_news_entries([original], source_id, db_session)
    [original_row] = await fetch_all(db_session)

    republish = NewsItem(
        title="Reworded Headline",
        link="https://bbc.co.uk/sport/articles/abc",
        pub_date=datetime(2024, 1, 1, 15, 30, tzinfo=UTC),
        external_id="https://bbc.co.uk/sport/articles/abc#1",
    )
    created = await insert_news_entries([republish], source_id, db_session)

    assert created == []

    # insert_news_entries updates the row via a Core statement, so the ORM
    # identity map still holds the pre-update instance -- drop it and re-read.
    db_session.expire_all()
    rows = await fetch_all(db_session)
    assert len(rows) == 1
    assert rows[0].id == original_row.id
    assert rows[0].title == "Reworded Headline"
    assert rows[0].date == datetime(2024, 1, 1, 15, 30, tzinfo=UTC)


async def test_insert_news_entries_with_mixed_new_and_republished_returns_only_new(
    db_session, source_id
):
    existing = make_news_item("ext-existing")
    await insert_news_entries([existing], source_id, db_session)

    new_item = make_news_item("ext-new")
    mixed_batch = [
        make_news_item("ext-existing", title="Reworded"),
        new_item,
    ]

    created = await insert_news_entries(mixed_batch, source_id, db_session)

    assert created == [new_item]

    rows = await fetch_all(db_session)
    assert {row.url for row in rows} == {
        "https://example.com/articles/ext-existing",
        "https://example.com/articles/ext-new",
    }


async def test_insert_news_entries_dedupes_within_a_single_batch(db_session, source_id):
    """Two items in one fetch with the same link must produce one row, not
    raise 'ON CONFLICT DO UPDATE command cannot affect row a second time'.
    First occurrence wins.
    """
    first = NewsItem(
        title="First seen",
        link="https://example.com/x",
        pub_date=datetime(2024, 1, 1, tzinfo=UTC),
        external_id="x-a",
    )
    second = NewsItem(
        title="Second seen",
        link="https://example.com/x",
        pub_date=datetime(2024, 1, 1, tzinfo=UTC),
        external_id="x-b",
    )

    created = await insert_news_entries([first, second], source_id, db_session)

    assert created == [first]

    rows = await fetch_all(db_session)
    assert len(rows) == 1
    assert rows[0].title == "First seen"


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


async def test_count_news_entries_excluding_tags_empty_muted_counts_every_tagged_entry(
    db_session, source_id, football_tag_id, ai_tag_id
):
    await insert_news_entries(
        [make_news_item("ext-football"), make_news_item("ext-ai")],
        source_id,
        db_session,
    )
    await insert_news_entries([make_news_item("ext-untagged")], source_id, db_session)
    await tag_entry("ext-football", football_tag_id, db_session)
    await tag_entry("ext-ai", ai_tag_id, db_session)

    assert await count_news_entries_excluding_tags([], db_session) == 2


async def test_count_news_entries_excluding_tags_drops_entries_whose_only_tag_is_muted(
    db_session, source_id, football_tag_id, ai_tag_id
):
    await insert_news_entries(
        [make_news_item("ext-football"), make_news_item("ext-ai")],
        source_id,
        db_session,
    )
    await tag_entry("ext-football", football_tag_id, db_session)
    await tag_entry("ext-ai", ai_tag_id, db_session)

    assert await count_news_entries_excluding_tags([football_tag_id], db_session) == 1
    assert (
        await count_news_entries_excluding_tags(
            [football_tag_id, ai_tag_id], db_session
        )
        == 0
    )


async def test_count_news_entries_excluding_tags_ignores_untagged_entries(
    db_session, source_id, football_tag_id
):
    await insert_news_entries([make_news_item("ext-untagged")], source_id, db_session)

    assert await count_news_entries_excluding_tags([], db_session) == 0


async def test_select_news_entries_excluding_tags_returns_non_muted_entries_only(
    db_session, test_user, source_id, football_tag_id, ai_tag_id
):
    await insert_news_entries(
        [make_news_item("ext-football"), make_news_item("ext-ai")],
        source_id,
        db_session,
    )
    await tag_entry("ext-football", football_tag_id, db_session)
    await tag_entry("ext-ai", ai_tag_id, db_session)

    items = await select_news_entries_excluding_tags(
        [football_tag_id], test_user.id, 20, 0, db_session
    )

    assert [item.external_id for item in items] == ["ext-ai"]


async def test_select_news_entries_excluding_tags_excludes_untagged_entries(
    db_session, test_user, source_id, football_tag_id
):
    await insert_news_entries(
        [make_news_item("ext-tagged"), make_news_item("ext-untagged")],
        source_id,
        db_session,
    )
    await tag_entry("ext-tagged", football_tag_id, db_session)

    items = await select_news_entries_excluding_tags(
        [], test_user.id, 20, 0, db_session
    )

    assert [item.external_id for item in items] == ["ext-tagged"]


async def test_select_news_entries_excluding_tags_maps_fields_and_includes_tag(
    db_session, test_user, source_id, football_tag_id
):
    await insert_news_entries(
        [make_news_item("ext-1", title="Breaking News")], source_id, db_session
    )
    await tag_entry("ext-1", football_tag_id, db_session)

    [item] = await select_news_entries_excluding_tags(
        [], test_user.id, 20, 0, db_session
    )

    assert item.id
    assert item.title == "Breaking News"
    assert item.url == "https://example.com/articles/ext-1"
    assert item.external_id == "ext-1"
    assert item.news_source.id == source_id
    assert item.news_source.name == "Reuters"
    assert item.news_source.feed_url == "https://example.com/reuters.xml"
    assert item.date.year == 2024
    assert item.tag is not None
    assert item.tag.id == football_tag_id
    assert item.tag.title == "Football"
    assert item.tag.category.name == "Sports"


async def test_select_news_entries_excluding_tags_orders_by_date_descending_and_pages(
    db_session, test_user, source_id, football_tag_id
):
    """These entries are all dated in 2024, far enough in the past that the
    formula's recency term hits `build_news_score_expression`'s decay-exponent
    clamp for every one of them, pinning it to the same fixed, negligible
    constant regardless of which of these three dates it is (`test_user` has
    no tag/entity preferences either, so tag_weight and entity_weight are 0.0
    too) -- every entry ties on score, and the `date DESC` tie-breaker in
    `select_news_entries_excluding_tags` is what actually decides this order.
    That tie-breaker, not personalization, is what this test covers.
    """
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

    all_items = await select_news_entries_excluding_tags(
        [], test_user.id, 20, 0, db_session
    )
    second_page = await select_news_entries_excluding_tags(
        [], test_user.id, 1, 1, db_session
    )
    past_the_end = await select_news_entries_excluding_tags(
        [], test_user.id, 1, 3, db_session
    )

    assert [item.external_id for item in all_items] == [
        "ext-newest",
        "ext-middle",
        "ext-oldest",
    ]
    assert [item.external_id for item in second_page] == ["ext-middle"]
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


async def test_select_news_entries_by_ids_defaults_content_to_none(
    db_session, source_id
):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)
    [entry] = await fetch_all(db_session)

    [item] = await select_news_entries_by_ids([entry.id], db_session)

    assert item.content is None


async def test_set_news_entry_content_persists_and_overwrites(db_session, source_id):
    await insert_news_entries([make_news_item("ext-1")], source_id, db_session)
    [entry] = await fetch_all(db_session)

    await set_news_entry_content(entry.id, "Clean article text.", db_session)
    [item] = await select_news_entries_by_ids([entry.id], db_session)
    assert item.content == "Clean article text."

    await set_news_entry_content(entry.id, None, db_session)
    [item] = await select_news_entries_by_ids([entry.id], db_session)
    assert item.content is None


async def test_count_news_feed_items_counts_a_group_as_one_item(db_session, source_id):
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    items = [make_news_item("ext-a"), make_news_item("ext-b"), make_news_item("ext-c")]
    await insert_news_entries(items, source_id, db_session)
    entry_ids = await select_news_entry_ids_by_external_ids(
        ["ext-a", "ext-b", "ext-c"], db_session
    )
    for entry_id in entry_ids:
        await set_news_entry_tag(entry_id, tag.id, db_session)
    group_id = await create_news_group("Group title", tag.id, entry_ids[:2], db_session)

    total = await count_news_feed_items([], db_session)

    # entry_ids[:2] collapse into one group item; entry_ids[2] stands alone.
    assert total == 2
    assert group_id  # sanity: the group was actually created


async def test_select_news_feed_item_ids_returns_group_and_entry_ids(
    db_session, source_id
):
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    items = [make_news_item("ext-a"), make_news_item("ext-b")]
    await insert_news_entries(items, source_id, db_session)
    entry_ids = await select_news_entry_ids_by_external_ids(
        ["ext-a", "ext-b"], db_session
    )
    for entry_id in entry_ids:
        await set_news_entry_tag(entry_id, tag.id, db_session)
    group_id = await create_news_group(
        "Group title", tag.id, [entry_ids[0]], db_session
    )

    item_ids = await select_news_feed_item_ids(
        [], "00000000-0000-0000-0000-000000000000", 10, 0, db_session
    )

    assert set(item_ids) == {group_id, entry_ids[1]}


async def test_select_news_feed_item_ids_respects_limit_and_offset(
    db_session, source_id
):
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    for i in range(3):
        await insert_news_entries([make_news_item(f"ext-{i}")], source_id, db_session)
    entry_ids = await select_news_entry_ids_by_external_ids(
        ["ext-0", "ext-1", "ext-2"], db_session
    )
    for entry_id in entry_ids:
        await set_news_entry_tag(entry_id, tag.id, db_session)

    page = await select_news_feed_item_ids(
        [], "00000000-0000-0000-0000-000000000000", 1, 1, db_session
    )

    assert len(page) == 1
