from unittest.mock import AsyncMock, Mock, patch

import httpx
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from api.domains.news.crud.entries import (
    select_news_entry_ids_by_external_ids,
    set_news_entries_classification_status,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from api.main import app
from api.platform.readers.rss_reader import RssNewsReader
from infrastructure.models.news import ClassificationStatus, FeedType, NewsEntryModel


def make_feed_xml(*items: tuple[str, str, str, str]) -> str:
    """Build a minimal RSS feed with one <item> per tuple"""
    items_xml = "".join(
        f"""
        <item>
          <title>{title}</title>
          <link>{link}</link>
          <pubDate>{pub_date}</pubDate>
          <guid>{guid}</guid>
        </item>
        """
        for title, link, pub_date, guid in items
    )
    return f"""<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        {items_xml}
      </channel>
    </rss>
    """


def mock_feed(feed_xml: str):
    """Patch `RssNewsReader._fetch_file` so ingestion never hits the real network.

    The reader instance is constructed inside `ingest_news_entries`, so we patch the
    method on the class rather than on an instance we don't have access to.
    """
    return patch.object(RssNewsReader, "_fetch_file", AsyncMock(return_value=feed_xml))


def mock_get_by_url(feed_xml_by_url: dict[str, str]):
    """Patch `httpx.AsyncClient.get` so each source's real `_fetch_file` runs
    against a canned response keyed by URL. Unlike `mock_feed`, this exercises
    `RssNewsReader`'s own network-error handling instead of bypassing it, so
    it can simulate one source's request failing while another succeeds.
    """

    async def fake_get(self, url, *args, **kwargs):
        if url not in feed_xml_by_url:
            raise httpx.ReadTimeout("timed out", request=httpx.Request("GET", url))
        return httpx.Response(
            200, request=httpx.Request("GET", url), text=feed_xml_by_url[url]
        )

    return patch.object(httpx.AsyncClient, "get", fake_get)


def mock_inngest_send():
    """Patch the Inngest client used by `ingest_news_entries` so tests never
    make a real network call to Inngest's event API."""
    mock_client = Mock()
    mock_client.send = AsyncMock(return_value=["event-id"])
    return patch(
        "api.domains.news.service.ingestion.get_inngest_client",
        return_value=mock_client,
    )


ADMIN_API_KEY = "test-admin-api-key"


async def post_ingest(headers: dict[str, str] | None = None) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/admin/ingest",
            headers={"X-API-Key": ADMIN_API_KEY} if headers is None else headers,
        )


async def fetch_all(db_session) -> list[NewsEntryModel]:
    result = await db_session.execute(select(NewsEntryModel))
    return list(result.scalars().all())


async def create_news_feed(db_session) -> None:
    """`ingest_news_entries` iterates persisted news feeds, so tests need one."""
    news_source = await insert_news_source("Test Source", False, db_session)
    await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )


async def test_ingest_persists_well_formed_items_and_returns_201(db_session):
    feed_xml = make_feed_xml(
        (
            "First Article",
            "https://example.com/articles/1",
            "Mon, 01 Jan 2024 10:00:00 GMT",
            "guid-1",
        ),
        (
            "Second Article",
            "https://example.com/articles/2",
            "Tue, 02 Jan 2024 11:00:00 GMT",
            "guid-2",
        ),
    )
    await create_news_feed(db_session)

    with mock_feed(feed_xml), mock_inngest_send():
        response = await post_ingest()

    assert response.status_code == 201
    assert response.json() == {"message": "Data ingested successfully!"}

    rows_by_external_id = {row.external_id: row for row in await fetch_all(db_session)}
    assert set(rows_by_external_id) == {"guid-1", "guid-2"}
    assert rows_by_external_id["guid-1"].title == "First Article"
    assert rows_by_external_id["guid-1"].url == "https://example.com/articles/1"
    assert rows_by_external_id["guid-2"].title == "Second Article"
    assert rows_by_external_id["guid-2"].url == "https://example.com/articles/2"


async def test_ingest_called_twice_with_same_feed_does_not_duplicate_rows(db_session):
    feed_xml = make_feed_xml(
        (
            "First Article",
            "https://example.com/articles/1",
            "Mon, 01 Jan 2024 10:00:00 GMT",
            "guid-1",
        ),
        (
            "Second Article",
            "https://example.com/articles/2",
            "Tue, 02 Jan 2024 11:00:00 GMT",
            "guid-2",
        ),
    )
    await create_news_feed(db_session)

    with mock_feed(feed_xml), mock_inngest_send():
        first_response = await post_ingest()
        second_response = await post_ingest()

    assert first_response.status_code == 201
    assert second_response.status_code == 201
    assert second_response.json() == {"message": "Data ingested successfully!"}

    rows = await fetch_all(db_session)
    assert {row.external_id for row in rows} == {"guid-1", "guid-2"}
    assert len(rows) == 2


async def test_ingest_persists_other_sources_when_one_source_times_out(db_session):
    """One slow/unreachable feed must not abort ingestion for every other
    source in the batch -- this reproduces the recurring httpx.ReadTimeout
    seen in production, which previously failed the whole request."""
    news_source = await insert_news_source("Test Source", False, db_session)
    working_url = "https://example.com/working.xml"
    await insert_news_feed(
        "Working Source", working_url, FeedType.RSS, news_source.id, db_session
    )
    await insert_news_feed(
        "Flaky Source",
        "https://example.com/flaky.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    feed_xml = make_feed_xml(
        (
            "First Article",
            "https://example.com/articles/1",
            "Mon, 01 Jan 2024 10:00:00 GMT",
            "guid-1",
        ),
    )

    with (
        mock_get_by_url({working_url: feed_xml}),
        mock_inngest_send(),
    ):
        response = await post_ingest()

    assert response.status_code == 201
    rows = await fetch_all(db_session)
    assert {row.external_id for row in rows} == {"guid-1"}


async def test_ingest_skips_malformed_item_and_persists_well_formed_ones(db_session):
    feed_xml = """<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        <item>
          <link>https://example.com/articles/missing-title</link>
          <pubDate>Wed, 03 Jan 2024 12:00:00 GMT</pubDate>
          <guid>guid-missing-title</guid>
        </item>
        <item>
          <title>Valid Article</title>
          <link>https://example.com/articles/valid</link>
          <pubDate>Thu, 04 Jan 2024 13:00:00 GMT</pubDate>
          <guid>guid-valid</guid>
        </item>
      </channel>
    </rss>
    """
    await create_news_feed(db_session)

    with mock_feed(feed_xml), mock_inngest_send():
        response = await post_ingest()

    assert response.status_code == 201
    assert response.json() == {"message": "Data ingested successfully!"}

    rows = await fetch_all(db_session)
    assert {row.external_id for row in rows} == {"guid-valid"}
    assert rows[0].title == "Valid Article"
    assert rows[0].url == "https://example.com/articles/valid"


async def test_ingest_returns_401_when_api_key_missing(db_session):
    response = await post_ingest(headers={})

    assert response.status_code == 401


async def test_ingest_returns_401_when_api_key_wrong(db_session):
    response = await post_ingest(headers={"X-API-Key": "wrong-key"})

    assert response.status_code == 401


async def test_ingest_sends_inngest_event_with_new_entry_ids(db_session):
    feed_xml = make_feed_xml(
        (
            "First Article",
            "https://example.com/articles/1",
            "Mon, 01 Jan 2024 10:00:00 GMT",
            "guid-1",
        ),
    )
    await create_news_feed(db_session)
    mock_client = Mock()
    mock_client.send = AsyncMock(return_value=["event-id"])

    with (
        mock_feed(feed_xml),
        patch(
            "api.domains.news.service.ingestion.get_inngest_client",
            return_value=mock_client,
        ),
    ):
        await post_ingest()

    [row] = await fetch_all(db_session)
    mock_client.send.assert_awaited_once()
    [sent_event] = mock_client.send.call_args.args
    assert sent_event.name == "news/entries.ingested"
    assert sent_event.data == {"entry_ids": [row.id]}


async def test_ingest_skips_inngest_event_when_no_new_entries(db_session):
    feed_xml = """<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
      </channel>
    </rss>
    """
    await create_news_feed(db_session)
    mock_client = Mock()
    mock_client.send = AsyncMock(return_value=["event-id"])

    with (
        mock_feed(feed_xml),
        patch(
            "api.domains.news.service.ingestion.get_inngest_client",
            return_value=mock_client,
        ),
    ):
        await post_ingest()

    mock_client.send.assert_not_awaited()


async def test_ingest_succeeds_even_when_inngest_send_fails(db_session):
    """If Inngest is unreachable (Dev Server not running locally, Cloud outage
    in production), that must not fail the ingest request itself -- tagging
    is a best-effort follow-on, not part of ingestion's contract."""
    feed_xml = make_feed_xml(
        (
            "First Article",
            "https://example.com/articles/1",
            "Mon, 01 Jan 2024 10:00:00 GMT",
            "guid-1",
        ),
    )
    await create_news_feed(db_session)
    mock_client = Mock()
    mock_client.send = AsyncMock(side_effect=httpx.ConnectError("connection refused"))

    with (
        mock_feed(feed_xml),
        patch(
            "api.domains.news.service.ingestion.get_inngest_client",
            return_value=mock_client,
        ),
    ):
        response = await post_ingest()

    assert response.status_code == 201
    assert response.json() == {"message": "Data ingested successfully!"}
    rows = await fetch_all(db_session)
    assert {row.external_id for row in rows} == {"guid-1"}


STATS_URL = "/admin/ingest/stats"


async def get_ingest_stats(params: dict | None = None) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(
            STATS_URL, params=params, headers={"X-API-Key": ADMIN_API_KEY}
        )


async def test_ingest_stats_returns_401_when_api_key_missing(db_session):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(STATS_URL)

    assert response.status_code == 401


async def test_ingest_stats_defaults_to_last_30_days_and_includes_every_tag(db_session):
    category = await insert_tag_category("Sports", db_session)
    await insert_tag("Football", category.id, db_session)

    response = await get_ingest_stats()

    assert response.status_code == 200
    body = response.json()
    assert body["start_date"] and body["end_date"]
    [entry] = body["distribution"]
    assert entry["tag_title"] == "Football"
    assert entry["count"] == 0
    assert body["uncategorized_count"] == 0


async def test_ingest_stats_uncategorized_count_reflects_entries_left_uncategorized(
    db_session,
):
    await create_news_feed(db_session)
    feed_xml = make_feed_xml(
        (
            "Unclear story",
            "https://example.com/unclear",
            "Thu, 15 Jan 2026 10:00:00 GMT",
            "ext-uncategorized",
        ),
        (
            "Clear story",
            "https://example.com/clear",
            "Thu, 15 Jan 2026 10:00:00 GMT",
            "ext-pending",
        ),
    )
    with mock_feed(feed_xml), mock_inngest_send():
        await post_ingest()
    [uncategorized_id] = await select_news_entry_ids_by_external_ids(
        ["ext-uncategorized"], db_session
    )
    await set_news_entries_classification_status(
        [uncategorized_id], ClassificationStatus.UNCATEGORIZED, "test-model", db_session
    )

    response = await get_ingest_stats(
        params={"start_date": "2026-01-01", "end_date": "2026-01-31"}
    )

    assert response.status_code == 200
    assert response.json()["uncategorized_count"] == 1


async def test_ingest_stats_counts_entries_within_explicit_range(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)
    await create_news_feed(db_session)
    feed_xml = make_feed_xml(
        (
            "A goal",
            "https://example.com/a-goal",
            "Thu, 15 Jan 2026 10:00:00 GMT",
            "ext-1",
        )
    )
    with mock_feed(feed_xml), mock_inngest_send():
        await post_ingest()
    [entry_id] = await select_news_entry_ids_by_external_ids(["ext-1"], db_session)
    await set_news_entry_tag(entry_id, football.id, db_session)

    response = await get_ingest_stats(
        params={"start_date": "2026-01-01", "end_date": "2026-01-31"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["start_date"] == "2026-01-01"
    assert body["end_date"] == "2026-01-31"
    [entry] = body["distribution"]
    assert entry["count"] == 1


async def test_ingest_stats_returns_422_when_start_date_after_end_date(db_session):
    response = await get_ingest_stats(
        params={"start_date": "2026-02-01", "end_date": "2026-01-01"}
    )

    assert response.status_code == 422


async def test_ingest_stats_sorts_distribution_by_count_descending(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)
    await insert_tag("Basketball", category.id, db_session)
    await create_news_feed(db_session)
    feed_xml = make_feed_xml(
        (
            "A goal",
            "https://example.com/a-goal",
            "Thu, 15 Jan 2026 10:00:00 GMT",
            "ext-1",
        )
    )
    with mock_feed(feed_xml), mock_inngest_send():
        await post_ingest()
    [entry_id] = await select_news_entry_ids_by_external_ids(["ext-1"], db_session)
    await set_news_entry_tag(entry_id, football.id, db_session)

    response = await get_ingest_stats(
        params={
            "start_date": "2026-01-01",
            "end_date": "2026-01-31",
            "sort_by": "count",
            "sort_dir": "desc",
        }
    )

    assert response.status_code == 200
    titles = [entry["tag_title"] for entry in response.json()["distribution"]]
    assert titles == ["Football", "Basketball"]


async def test_ingest_stats_returns_422_for_invalid_sort_by(db_session):
    response = await get_ingest_stats(params={"sort_by": "bogus"})

    assert response.status_code == 422


async def test_ingest_stats_returns_422_for_invalid_sort_dir(db_session):
    response = await get_ingest_stats(params={"sort_by": "count", "sort_dir": "bogus"})

    assert response.status_code == 422


async def test_ingest_stats_includes_tag_percentage_per_entry(db_session):
    sports = await insert_tag_category("Sports", db_session)
    politics = await insert_tag_category("Politics", db_session)
    football = await insert_tag("Football", sports.id, db_session)
    # Left untagged -- Basketball has 0 entries even though it shares the
    # Sports category with Football, which has 1.
    await insert_tag("Basketball", sports.id, db_session)
    elections = await insert_tag("Elections", politics.id, db_session)
    await create_news_feed(db_session)
    feed_xml = make_feed_xml(
        (
            "A goal",
            "https://example.com/a-goal",
            "Thu, 15 Jan 2026 10:00:00 GMT",
            "ext-football",
        ),
        (
            "A vote",
            "https://example.com/a-vote",
            "Thu, 15 Jan 2026 10:00:00 GMT",
            "ext-elections",
        ),
        (
            "Another vote",
            "https://example.com/another-vote",
            "Thu, 15 Jan 2026 10:00:00 GMT",
            "ext-elections-2",
        ),
    )
    with mock_feed(feed_xml), mock_inngest_send():
        await post_ingest()
    [football_entry_id] = await select_news_entry_ids_by_external_ids(
        ["ext-football"], db_session
    )
    [elections_entry_id] = await select_news_entry_ids_by_external_ids(
        ["ext-elections"], db_session
    )
    [elections_entry_id_2] = await select_news_entry_ids_by_external_ids(
        ["ext-elections-2"], db_session
    )
    await set_news_entry_tag(football_entry_id, football.id, db_session)
    await set_news_entry_tag(elections_entry_id, elections.id, db_session)
    await set_news_entry_tag(elections_entry_id_2, elections.id, db_session)

    response = await get_ingest_stats(
        params={"start_date": "2026-01-01", "end_date": "2026-01-31"}
    )

    assert response.status_code == 200
    percentages_by_tag = {
        entry["tag_title"]: entry["tag_percentage"]
        for entry in response.json()["distribution"]
    }
    # Football = 1 / 3 entries total * 100 = 33.3%.
    assert percentages_by_tag["Football"] == 33.3
    # Basketball has no tagged entries -- it must get 0%, not Sports'
    # combined share (which is what a category-level percentage would give
    # it, and is the bug this per-tag definition fixes).
    assert percentages_by_tag["Basketball"] == 0.0
    # Elections = 2 / 3 entries total * 100 = 66.7%.
    assert percentages_by_tag["Elections"] == 66.7


async def test_ingest_stats_sorts_distribution_by_tag_percentage_descending(
    db_session,
):
    sports = await insert_tag_category("Sports", db_session)
    politics = await insert_tag_category("Politics", db_session)
    football = await insert_tag("Football", sports.id, db_session)
    elections = await insert_tag("Elections", politics.id, db_session)
    await create_news_feed(db_session)
    feed_xml = make_feed_xml(
        (
            "A goal",
            "https://example.com/a-goal",
            "Thu, 15 Jan 2026 10:00:00 GMT",
            "ext-football",
        ),
        (
            "A vote",
            "https://example.com/a-vote",
            "Thu, 15 Jan 2026 10:00:00 GMT",
            "ext-elections",
        ),
        (
            "Another vote",
            "https://example.com/another-vote",
            "Thu, 15 Jan 2026 10:00:00 GMT",
            "ext-elections-2",
        ),
    )
    with mock_feed(feed_xml), mock_inngest_send():
        await post_ingest()
    [football_entry_id] = await select_news_entry_ids_by_external_ids(
        ["ext-football"], db_session
    )
    [elections_entry_id] = await select_news_entry_ids_by_external_ids(
        ["ext-elections"], db_session
    )
    [elections_entry_id_2] = await select_news_entry_ids_by_external_ids(
        ["ext-elections-2"], db_session
    )
    await set_news_entry_tag(football_entry_id, football.id, db_session)
    await set_news_entry_tag(elections_entry_id, elections.id, db_session)
    await set_news_entry_tag(elections_entry_id_2, elections.id, db_session)

    response = await get_ingest_stats(
        params={
            "start_date": "2026-01-01",
            "end_date": "2026-01-31",
            "sort_by": "tag_percentage",
            "sort_dir": "desc",
        }
    )

    assert response.status_code == 200
    titles = [entry["tag_title"] for entry in response.json()["distribution"]]
    assert titles == ["Elections", "Football"]


async def test_ingest_stats_returns_422_for_invalid_tag_percentage_sort_by(
    db_session,
):
    response = await get_ingest_stats(params={"sort_by": "tag_percentage_typo"})

    assert response.status_code == 422
