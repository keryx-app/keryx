"""Integration tests for the news-entry crud (api/domains/news/crud/entries.py)
and per-feed stats, against a real Postgres (see
tests/integration/conftest.py).
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from api.domains.news.crud.entries import (
    count_entries_published_since,
    count_news_entries_by_classification_status,
    count_news_entries_filtered,
    insert_news_entries,
    select_news_entries_by_ids,
    select_news_entries_filtered,
    select_news_entry_ids_by_external_ids,
    set_news_entries_classification_status,
    set_news_entry_content,
    update_missing_news_entry_summaries,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import (
    insert_news_feed,
    insert_news_source,
    select_news_feed_stats,
)
from api.domains.news.types import NewsItem
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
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


async def _make_paywalled_and_free_entries(db_session) -> tuple[str, str]:
    """Persists one entry from a paywalled source and one from a free
    source, returning their ids in that order."""
    paywalled_source = await insert_news_source("Paywalled Source", True, db_session)
    paywalled_feed = await insert_news_feed(
        "Paywalled Feed",
        "https://example.com/paywalled.xml",
        FeedType.RSS,
        paywalled_source.id,
        db_session,
    )
    free_source = await insert_news_source("Free Source", False, db_session)
    free_feed = await insert_news_feed(
        "Free Feed",
        "https://example.com/free.xml",
        FeedType.RSS,
        free_source.id,
        db_session,
    )
    await insert_news_entries(
        [make_news_item("ext-paywalled")], paywalled_feed.id, db_session
    )
    await insert_news_entries([make_news_item("ext-free")], free_feed.id, db_session)
    [paywalled_id] = await select_news_entry_ids_by_external_ids(
        ["ext-paywalled"], db_session
    )
    [free_id] = await select_news_entry_ids_by_external_ids(["ext-free"], db_session)
    return paywalled_id, free_id


@pytest.fixture
async def feed_id(db_session) -> str:
    """A persisted `NewsFeed` id, since `news_entries.news_feed_id` is not null."""
    news_source = await insert_news_source("Reuters Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    return source.id


async def test_insert_news_entries_persists_new_items_and_returns_them(
    db_session, feed_id
):
    items = [make_news_item("ext-1"), make_news_item("ext-2")]

    created = await insert_news_entries(items, feed_id, db_session)

    assert created == items

    rows = await fetch_all(db_session)
    assert {row.url for row in rows} == {
        "https://example.com/articles/ext-1",
        "https://example.com/articles/ext-2",
    }


async def test_insert_news_entries_republish_updates_title_but_keeps_original_date(
    db_session, feed_id
):
    """A re-publish arrives with the same <link> (so the same url), a
    bumped guid and a later pubDate. It must refresh the title on the
    existing row, keep the row's id and its ORIGINAL date (so the article
    doesn't jump back to the top of the feed), and NOT be reported as
    newly inserted.
    """
    original = NewsItem(
        title="Original Title",
        link="https://bbc.co.uk/sport/articles/abc",
        pub_date=datetime(2024, 1, 1, 10, 0, tzinfo=UTC),
        external_id="https://bbc.co.uk/sport/articles/abc#0",
    )
    await insert_news_entries([original], feed_id, db_session)
    [original_row] = await fetch_all(db_session)

    republish = NewsItem(
        title="Reworded Headline",
        link="https://bbc.co.uk/sport/articles/abc",
        pub_date=datetime(2024, 1, 1, 15, 30, tzinfo=UTC),
        external_id="https://bbc.co.uk/sport/articles/abc#1",
    )
    created = await insert_news_entries([republish], feed_id, db_session)

    assert created == []

    # insert_news_entries updates the row via a Core statement, so the ORM
    # identity map still holds the pre-update instance -- drop it and re-read.
    db_session.expire_all()
    rows = await fetch_all(db_session)
    assert len(rows) == 1
    assert rows[0].id == original_row.id
    assert rows[0].title == "Reworded Headline"
    assert rows[0].date == datetime(2024, 1, 1, 10, 0, tzinfo=UTC)


async def test_insert_news_entries_stores_the_summary(db_session, feed_id):
    with_summary = make_news_item("ext-1").model_copy(
        update={"summary": "The pilot was rescued."}
    )
    without_summary = make_news_item("ext-2")

    await insert_news_entries([with_summary, without_summary], feed_id, db_session)

    rows = {row.external_id: row for row in await fetch_all(db_session)}
    assert rows["ext-1"].summary == "The pilot was rescued."
    assert rows["ext-2"].summary is None


async def test_insert_news_entries_republish_refreshes_the_summary(db_session, feed_id):
    original = make_news_item("ext-1").model_copy(update={"summary": "First take."})
    await insert_news_entries([original], feed_id, db_session)

    republish = original.model_copy(update={"summary": "Reworded take."})
    await insert_news_entries([republish], feed_id, db_session)

    db_session.expire_all()
    [row] = await fetch_all(db_session)
    assert row.summary == "Reworded take."


async def test_insert_news_entries_republish_without_a_summary_keeps_the_old_one(
    db_session, feed_id
):
    original = make_news_item("ext-1").model_copy(update={"summary": "First take."})
    await insert_news_entries([original], feed_id, db_session)

    await insert_news_entries([make_news_item("ext-1")], feed_id, db_session)

    db_session.expire_all()
    [row] = await fetch_all(db_session)
    assert row.summary == "First take."


async def test_insert_news_entries_reingest_without_pubdate_keeps_first_seen_date(
    db_session, feed_id
):
    """formula1.com's feed has no <pubDate>, so RssNewsReader stamps every
    item with "now" on every fetch. Re-ingesting the same article on the
    next cron run must not move its date to that run's "now".
    """
    first_run = NewsItem(
        title="Antonelli wins in Austin",
        link="https://www.formula1.com/en/latest/article/antonelli-wins.abc",
        pub_date=datetime(2026, 10, 20, 18, 0, tzinfo=UTC),
        external_id="https://www.formula1.com/en/latest/article/antonelli-wins.abc",
    )
    await insert_news_entries([first_run], feed_id, db_session)

    next_run = first_run.model_copy(
        update={"pub_date": datetime(2026, 10, 20, 18, 30, tzinfo=UTC)}
    )
    await insert_news_entries([next_run], feed_id, db_session)

    db_session.expire_all()
    [row] = await fetch_all(db_session)
    assert row.date == datetime(2026, 10, 20, 18, 0, tzinfo=UTC)


async def test_insert_news_entries_with_mixed_new_and_republished_returns_only_new(
    db_session, feed_id
):
    existing = make_news_item("ext-existing")
    await insert_news_entries([existing], feed_id, db_session)

    new_item = make_news_item("ext-new")
    mixed_batch = [
        make_news_item("ext-existing", title="Reworded"),
        new_item,
    ]

    created = await insert_news_entries(mixed_batch, feed_id, db_session)

    assert created == [new_item]

    rows = await fetch_all(db_session)
    assert {row.url for row in rows} == {
        "https://example.com/articles/ext-existing",
        "https://example.com/articles/ext-new",
    }


async def test_insert_news_entries_dedupes_within_a_single_batch(db_session, feed_id):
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

    created = await insert_news_entries([first, second], feed_id, db_session)

    assert created == [first]

    rows = await fetch_all(db_session)
    assert len(rows) == 1
    assert rows[0].title == "First seen"


async def test_insert_news_entries_with_empty_list_returns_empty_list(
    db_session, feed_id
):
    created = await insert_news_entries([], feed_id, db_session)

    assert created == []

    rows = await fetch_all(db_session)
    assert rows == []


async def test_select_news_entries_by_ids_returns_only_matching_entries(
    db_session, feed_id
):
    await insert_news_entries(
        [
            make_news_item("ext-1", title="First"),
            make_news_item("ext-2", title="Second"),
        ],
        feed_id,
        db_session,
    )
    rows = await fetch_all(db_session)
    first_id = next(row.id for row in rows if row.external_id == "ext-1")

    result = await select_news_entries_by_ids([first_id], db_session)

    assert [entry.id for entry in result] == [first_id]
    assert result[0].title == "First"


async def test_select_news_entries_by_ids_includes_tag_and_category_when_tagged(
    db_session, feed_id
):
    await insert_news_entries([make_news_item("ext-1")], feed_id, db_session)
    [entry] = await fetch_all(db_session)
    category = await insert_tag_category("Sports", db_session)
    tag = await insert_tag("Football", category.id, db_session)
    await set_news_entry_tag(entry.id, tag.id, db_session)

    [item] = await select_news_entries_by_ids([entry.id], db_session)

    assert item.tag is not None
    assert item.tag.title == "Football"
    assert item.tag.category.name == "Sports"


async def test_select_news_entries_by_ids_returns_none_tag_when_untagged(
    db_session, feed_id
):
    await insert_news_entries([make_news_item("ext-1")], feed_id, db_session)
    [entry] = await fetch_all(db_session)

    [item] = await select_news_entries_by_ids([entry.id], db_session)

    assert item.tag is None


async def test_select_news_entries_by_ids_with_empty_list_returns_empty_list(
    db_session, feed_id
):
    await insert_news_entries([make_news_item("ext-1")], feed_id, db_session)

    result = await select_news_entries_by_ids([], db_session)

    assert result == []


async def test_select_news_entry_ids_by_external_ids_returns_matching_ids(
    db_session, feed_id
):
    await insert_news_entries(
        [make_news_item("ext-1"), make_news_item("ext-2")], feed_id, db_session
    )
    rows = await fetch_all(db_session)
    expected_id = next(row.id for row in rows if row.external_id == "ext-1")

    result = await select_news_entry_ids_by_external_ids(["ext-1"], db_session)

    assert result == [expected_id]


async def test_select_news_entry_ids_by_external_ids_with_empty_list_returns_empty_list(
    db_session, feed_id
):
    await insert_news_entries([make_news_item("ext-1")], feed_id, db_session)

    result = await select_news_entry_ids_by_external_ids([], db_session)

    assert result == []


async def test_set_news_entries_classification_status_updates_all_given_ids(
    db_session, feed_id
):
    await insert_news_entries(
        [make_news_item("ext-1"), make_news_item("ext-2"), make_news_item("ext-3")],
        feed_id,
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
    db_session, feed_id
):
    await insert_news_entries([make_news_item("ext-1")], feed_id, db_session)

    await set_news_entries_classification_status(
        [], ClassificationStatus.FAILED, "claude-haiku-4-5", db_session
    )

    [unchanged] = await fetch_all(db_session)
    assert unchanged.classification_status == ClassificationStatus.PENDING
    assert unchanged.classification_model is None


async def test_count_news_entries_by_classification_status_filters_by_status_and_date(
    db_session, feed_id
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
        feed_id,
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
    db_session, feed_id
):
    await insert_news_entries([make_news_item("ext-1")], feed_id, db_session)

    count = await count_news_entries_by_classification_status(
        ClassificationStatus.UNCATEGORIZED,
        datetime(2024, 1, 1, tzinfo=UTC),
        datetime(2024, 1, 31, tzinfo=UTC),
        db_session,
    )

    assert count == 0


async def test_classification_status_defaults_to_pending_on_new_entry(
    db_session, feed_id
):
    [created] = await insert_news_entries(
        [make_news_item("ext-1")], feed_id, db_session
    )

    [item] = await select_news_entries_by_ids(
        (await select_news_entry_ids_by_external_ids(["ext-1"], db_session)), db_session
    )

    assert item.classification_status == ClassificationStatus.PENDING


async def test_select_news_entries_filtered_by_tag_id(db_session, feed_id):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)
    ai = await insert_tag("AI", category.id, db_session)
    await insert_news_entries(
        [make_news_item("ext-football"), make_news_item("ext-ai")],
        feed_id,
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


async def test_select_news_entries_filtered_by_feed_id(db_session, feed_id):
    other_news_source = await insert_news_source("AP Test Source", False, db_session)
    other_source = await insert_news_feed(
        "AP",
        "https://example.com/ap.xml",
        FeedType.RSS,
        other_news_source.id,
        db_session,
    )
    await insert_news_entries([make_news_item("ext-1")], feed_id, db_session)
    await insert_news_entries([make_news_item("ext-2")], other_source.id, db_session)

    total = await count_news_entries_filtered(None, feed_id, False, db_session)
    items = await select_news_entries_filtered(None, feed_id, False, 20, 0, db_session)

    assert total == 1
    assert items[0].news_feed.id == feed_id


async def test_select_news_entries_filtered_uncategorized_only(db_session, feed_id):
    await insert_news_entries(
        [make_news_item("ext-pending"), make_news_item("ext-uncategorized")],
        feed_id,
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


async def test_ingested_at_defaults_to_now_on_insert(db_session, feed_id):
    # The default is Postgres now(), the start time of the transaction, so
    # read the bounds from the database clock and commit first: otherwise
    # the insert would run in the transaction the feed_id fixture opened
    # before `before` was taken.
    before = await db_session.scalar(select(func.clock_timestamp()))
    await db_session.commit()

    await insert_news_entries([make_news_item("ext-1")], feed_id, db_session)

    [row] = await fetch_all(db_session)
    after = await db_session.scalar(select(func.clock_timestamp()))
    assert before <= row.ingested_at <= after


async def test_select_news_feed_stats_counts_total_and_last_24h(db_session):
    reuters_source = await insert_news_source("Reuters Test Source", False, db_session)
    reuters = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        reuters_source.id,
        db_session,
    )
    ap_source = await insert_news_source("AP Test Source", False, db_session)
    empty_source = await insert_news_feed(
        "AP", "https://example.com/ap.xml", FeedType.RSS, ap_source.id, db_session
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

    stats = await select_news_feed_stats(
        datetime.now(UTC) - timedelta(hours=24), db_session
    )

    assert stats[reuters.id].total_ingested == 2
    assert stats[reuters.id].ingested_last_24h == 1
    assert stats[empty_source.id].total_ingested == 0
    assert stats[empty_source.id].ingested_last_24h == 0


async def test_select_news_entries_by_ids_defaults_content_to_none(db_session, feed_id):
    await insert_news_entries([make_news_item("ext-1")], feed_id, db_session)
    [entry] = await fetch_all(db_session)

    [item] = await select_news_entries_by_ids([entry.id], db_session)

    assert item.content is None


async def test_set_news_entry_content_persists_and_overwrites(db_session, feed_id):
    await insert_news_entries([make_news_item("ext-1")], feed_id, db_session)
    [entry] = await fetch_all(db_session)

    await set_news_entry_content(entry.id, "Clean article text.", db_session)
    [item] = await select_news_entries_by_ids([entry.id], db_session)
    assert item.content == "Clean article text."

    await set_news_entry_content(entry.id, None, db_session)
    [item] = await select_news_entries_by_ids([entry.id], db_session)
    assert item.content is None


async def test_select_news_entries_by_ids_reports_is_paywalled_from_the_entrys_source(
    db_session,
):
    paywalled_id, free_id = await _make_paywalled_and_free_entries(db_session)

    items = await select_news_entries_by_ids([paywalled_id, free_id], db_session)

    is_paywalled_by_id = {item.id: item.is_paywalled for item in items}
    assert is_paywalled_by_id == {paywalled_id: True, free_id: False}


async def test_select_news_entries_filtered_reports_is_paywalled_from_the_entrys_source(
    db_session,
):
    paywalled_id, free_id = await _make_paywalled_and_free_entries(db_session)

    items = await select_news_entries_filtered(None, None, False, 10, 0, db_session)

    is_paywalled_by_id = {item.id: item.is_paywalled for item in items}
    assert is_paywalled_by_id[paywalled_id] is True
    assert is_paywalled_by_id[free_id] is False


async def test_count_entries_published_since_counts_by_publish_date(db_session):
    """Counts `since <= date < until`: an article dated at or after `until`
    (arrived mid-run, or future-dated) is left out."""
    source = await insert_news_source("Count Source", False, db_session)
    feed = await insert_news_feed(
        "Count Feed",
        "https://example.com/count.xml",
        FeedType.RSS,
        source.id,
        db_session,
    )
    since = datetime(2026, 11, 1, tzinfo=UTC)
    until = since + timedelta(days=10)
    items = [
        NewsItem(
            title=external_id,
            link=f"https://example.com/{external_id}",
            pub_date=published,
            external_id=external_id,
        )
        for external_id, published in [
            ("in-1", since),
            ("in-2", since + timedelta(days=5)),
            ("out", since - timedelta(seconds=1)),
            ("at-until", until),
            ("after-until", until + timedelta(days=1)),
        ]
    ]
    await insert_news_entries(items, feed.id, db_session)

    assert await count_entries_published_since(since, until, db_session) == 2


async def test_update_missing_news_entry_summaries_fills_only_missing_ones(
    db_session, feed_id
):
    await insert_news_entries(
        [
            make_news_item("ext-missing"),
            make_news_item("ext-has-one").model_copy(update={"summary": "Kept."}),
            make_news_item("ext-not-listed"),
        ],
        feed_id,
        db_session,
    )

    updated = await update_missing_news_entry_summaries(
        {
            "https://example.com/articles/ext-missing": "Filled in.",
            "https://example.com/articles/ext-has-one": "Ignored.",
            "https://example.com/articles/unknown": "Ignored too.",
        },
        db_session,
    )

    assert updated == 1
    db_session.expire_all()
    rows = {row.external_id: row.summary for row in await fetch_all(db_session)}
    assert rows == {
        "ext-missing": "Filled in.",
        "ext-has-one": "Kept.",
        "ext-not-listed": None,
    }


async def test_update_missing_news_entry_summaries_with_nothing_is_a_noop(
    db_session,
):
    assert await update_missing_news_entry_summaries({}, db_session) == 0
