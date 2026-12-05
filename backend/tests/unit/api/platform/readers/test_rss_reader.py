"""Unit tests for RssNewsReader.

These tests mock the network call (`_fetch_file`) so no real HTTP request is
made, and exercise only the parsing/orchestration logic in `RssNewsReader`.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import httpx
import pytest

from api.platform.readers.rss_reader import RssNewsItem, RssNewsReader

RSS_URL = "https://example.com/feed.xml"


def make_reader(feed_xml: str) -> RssNewsReader:
    """Build a reader whose `_fetch_file` resolves to the given XML string."""
    reader = RssNewsReader(RSS_URL)
    reader._fetch_file = AsyncMock(return_value=feed_xml)
    return reader


async def collect(reader: RssNewsReader) -> list[RssNewsItem]:
    return [item async for item in reader.read()]


async def test_read_yields_one_item_per_well_formed_entry():
    feed_xml = """<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        <item>
          <title>First Article</title>
          <link>https://example.com/articles/1</link>
          <pubDate>Mon, 01 Jan 2024 10:00:00 GMT</pubDate>
          <guid>https://example.com/articles/1</guid>
        </item>
        <item>
          <title>Second Article</title>
          <link>https://example.com/articles/2</link>
          <pubDate>Tue, 02 Jan 2024 11:00:00 GMT</pubDate>
          <guid>https://example.com/articles/2</guid>
        </item>
      </channel>
    </rss>
    """
    reader = make_reader(feed_xml)

    items = await collect(reader)

    assert items == [
        RssNewsItem(
            title="First Article",
            link="https://example.com/articles/1",
            pub_date=datetime(2024, 1, 1, 10, 0, 0, tzinfo=UTC),
            external_id="https://example.com/articles/1",
        ),
        RssNewsItem(
            title="Second Article",
            link="https://example.com/articles/2",
            pub_date=datetime(2024, 1, 2, 11, 0, 0, tzinfo=UTC),
            external_id="https://example.com/articles/2",
        ),
    ]


async def test_read_normalizes_a_named_us_timezone_abbreviation_to_utc():
    """Regression test for American sources (e.g. ESPN) that stamp pubDate
    with a static `EST` even while their real local clock is on daylight
    saving -- see api.platform.readers.dates.parse_pub_date for the full story."""
    feed_xml = """<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        <item>
          <title>Source: Chelsea weighing move for Villa's Martinez</title>
          <link>https://www.espn.com/soccer/story/_/id/49733548</link>
          <pubDate>Wed, 26 Aug 2026 15:56:44 EST</pubDate>
          <guid>US-EN-49733548</guid>
        </item>
      </channel>
    </rss>
    """
    reader = make_reader(feed_xml)

    items = await collect(reader)

    assert items == [
        RssNewsItem(
            title="Source: Chelsea weighing move for Villa's Martinez",
            link="https://www.espn.com/soccer/story/_/id/49733548",
            pub_date=datetime(2026, 8, 26, 19, 56, 44, tzinfo=UTC),
            external_id="US-EN-49733548",
        ),
    ]


@pytest.mark.parametrize("missing_tag", ["title", "link"])
async def test_read_skips_item_missing_a_required_field(missing_tag, caplog):
    tags = {
        "title": "<title>Only Item</title>",
        "link": "<link>https://example.com/articles/only</link>",
        "pubDate": "<pubDate>Wed, 03 Jan 2024 12:00:00 GMT</pubDate>",
        "guid": "<guid>https://example.com/articles/only</guid>",
    }
    del tags[missing_tag]
    malformed_item = f"<item>{''.join(tags.values())}</item>"

    feed_xml = f"""<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        {malformed_item}
      </channel>
    </rss>
    """
    reader = make_reader(feed_xml)

    with caplog.at_level("WARNING"):
        items = await collect(reader)

    assert items == []
    assert "Skipping malformed RSS item" in caplog.text


async def test_read_falls_back_to_link_as_external_id_when_guid_is_missing():
    """`guid` is optional per the RSS 2.0 spec, and some real feeds (e.g.
    bellingcat) intermittently omit it. Missing `guid` must not cause the
    item to be dropped -- see KER-89. The link is used as the external id
    instead, so cross-run dedup still works."""
    feed_xml = """<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        <item>
          <title>No Guid</title>
          <link>https://example.com/articles/no-guid</link>
          <pubDate>Wed, 03 Jan 2024 12:00:00 GMT</pubDate>
        </item>
      </channel>
    </rss>
    """
    reader = make_reader(feed_xml)

    items = await collect(reader)

    assert items == [
        RssNewsItem(
            title="No Guid",
            link="https://example.com/articles/no-guid",
            pub_date=datetime(2024, 1, 3, 12, 0, 0, tzinfo=UTC),
            external_id="https://example.com/articles/no-guid",
        ),
    ]


async def test_read_falls_back_to_current_time_when_pub_date_is_missing(monkeypatch):
    """`pubDate` is optional per the RSS 2.0 spec, and some real feeds (e.g.
    formula1.com) omit it on every item. Missing `pubDate` must not cause the
    item to be dropped -- see KER-87, where this silently blocked ingestion
    of entire sources."""
    fixed_now = datetime(2026, 8, 27, 12, 0, 0, tzinfo=UTC)

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed_now

    monkeypatch.setattr("api.platform.readers.rss_reader.datetime", FixedDateTime)

    feed_xml = """<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        <item>
          <title>No Pub Date</title>
          <link>https://example.com/articles/no-pub-date</link>
          <guid>https://example.com/articles/no-pub-date</guid>
        </item>
      </channel>
    </rss>
    """
    reader = make_reader(feed_xml)

    items = await collect(reader)

    assert items == [
        RssNewsItem(
            title="No Pub Date",
            link="https://example.com/articles/no-pub-date",
            pub_date=fixed_now,
            external_id="https://example.com/articles/no-pub-date",
        ),
    ]


async def test_read_skips_item_with_an_unparseable_pub_date(caplog):
    feed_xml = """<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        <item>
          <title>Only Item</title>
          <link>https://example.com/articles/only</link>
          <pubDate>not a date</pubDate>
          <guid>https://example.com/articles/only</guid>
        </item>
      </channel>
    </rss>
    """
    reader = make_reader(feed_xml)

    with caplog.at_level("WARNING"):
        items = await collect(reader)

    assert items == []
    assert "Skipping malformed RSS item" in caplog.text


async def test_read_continues_yielding_well_formed_items_after_a_malformed_one():
    feed_xml = """<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
        <item>
          <title>Missing Link</title>
          <pubDate>Wed, 03 Jan 2024 12:00:00 GMT</pubDate>
          <guid>https://example.com/articles/missing-link</guid>
        </item>
        <item>
          <title>Valid Article</title>
          <link>https://example.com/articles/valid</link>
          <pubDate>Thu, 04 Jan 2024 13:00:00 GMT</pubDate>
          <guid>https://example.com/articles/valid</guid>
        </item>
      </channel>
    </rss>
    """
    reader = make_reader(feed_xml)

    items = await collect(reader)

    assert items == [
        RssNewsItem(
            title="Valid Article",
            link="https://example.com/articles/valid",
            pub_date=datetime(2024, 1, 4, 13, 0, 0, tzinfo=UTC),
            external_id="https://example.com/articles/valid",
        ),
    ]


async def test_read_yields_nothing_for_empty_feed():
    feed_xml = """<?xml version="1.0"?>
    <rss version="2.0">
      <channel>
      </channel>
    </rss>
    """
    reader = make_reader(feed_xml)

    items = await collect(reader)

    assert items == []


async def test_fetch_file_returns_none_and_logs_warning_on_non_200_response(
    monkeypatch, caplog
):
    request = httpx.Request("GET", RSS_URL)
    response = httpx.Response(status_code=404, request=request)

    async def fake_get(self, url, *args, **kwargs):
        return response

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    reader = RssNewsReader(RSS_URL)

    with caplog.at_level("WARNING"):
        result = await reader._fetch_file()

    assert result is None
    assert "could not be fetched" in caplog.text
    assert "404" in caplog.text
    assert RSS_URL in caplog.text


async def test_read_yields_nothing_without_raising_when_fetch_fails():
    reader = RssNewsReader(RSS_URL)
    reader._fetch_file = AsyncMock(return_value=None)

    items = await collect(reader)

    assert items == []


async def test_read_yields_nothing_and_logs_warning_for_unparseable_content(caplog):
    reader = make_reader("this is not valid xml")

    with caplog.at_level("WARNING"):
        items = await collect(reader)

    assert items == []
    assert "could not be parsed" in caplog.text
    assert RSS_URL in caplog.text


async def test_fetch_file_returns_none_and_logs_warning_on_timeout(monkeypatch, caplog):
    async def fake_get(self, url, *args, **kwargs):
        raise httpx.ReadTimeout("timed out", request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    reader = RssNewsReader(RSS_URL)

    with caplog.at_level("WARNING"):
        result = await reader._fetch_file()

    assert result is None
    assert "could not be fetched" in caplog.text
    assert RSS_URL in caplog.text


async def test_fetch_file_uses_a_bounded_timeout(monkeypatch):
    """A source that never responds must not hang the request forever --
    httpx's own default (5s) is what caused the ReadTimeouts seen in
    production, so the client must configure its own explicit timeout
    rather than relying on that default."""
    captured_kwargs = {}
    real_init = httpx.AsyncClient.__init__

    def capturing_init(self, *args, **kwargs):
        captured_kwargs.update(kwargs)
        real_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", capturing_init)
    reader = RssNewsReader(RSS_URL)

    async def fake_get(self, url, *args, **kwargs):
        raise httpx.ReadTimeout("timed out", request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    await reader._fetch_file()

    assert "timeout" in captured_kwargs
    assert captured_kwargs["timeout"] != httpx.USE_CLIENT_DEFAULT


async def test_fetch_file_sends_a_browser_user_agent(monkeypatch):
    """Some sources sit behind a CDN/WAF (e.g. europarl.europa.eu) that
    answers httpx's default `python-httpx/x.y` User-Agent with a 202 and an
    empty body. The client must send a browser-like User-Agent so those
    feeds are served their real content -- see KER-89."""
    captured_kwargs = {}
    real_init = httpx.AsyncClient.__init__

    def capturing_init(self, *args, **kwargs):
        captured_kwargs.update(kwargs)
        real_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", capturing_init)
    reader = RssNewsReader(RSS_URL)

    request = httpx.Request("GET", RSS_URL)
    response = httpx.Response(status_code=200, request=request, text="<rss></rss>")

    async def fake_get(self, url, *args, **kwargs):
        return response

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    await reader._fetch_file()

    user_agent = captured_kwargs.get("headers", {}).get("User-Agent", "")
    assert "Mozilla/5.0" in user_agent


async def test_fetch_file_follows_redirects(monkeypatch, caplog):
    """Some sources (e.g. France 24) 301-redirect their RSS feeds to a new
    path. httpx does not follow redirects by default, so without explicitly
    enabling it the reader treats every redirected source as unfetchable."""
    captured_kwargs = {}
    real_init = httpx.AsyncClient.__init__

    def capturing_init(self, *args, **kwargs):
        captured_kwargs.update(kwargs)
        real_init(self, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", capturing_init)
    reader = RssNewsReader(RSS_URL)

    request = httpx.Request("GET", RSS_URL)
    response = httpx.Response(status_code=200, request=request, text="<rss></rss>")

    async def fake_get(self, url, *args, **kwargs):
        return response

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)

    with caplog.at_level("WARNING"):
        result = await reader._fetch_file()

    assert captured_kwargs.get("follow_redirects") is True
    assert result == "<rss></rss>"
    assert "could not be fetched" not in caplog.text


def _single_item_feed(extra: str, title: str = "Jet goes down near Hormuz") -> str:
    return f"""<?xml version="1.0"?>
    <rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
      <channel>
        <item>
          <title>{title}</title>
          <link>https://example.com/articles/1</link>
          <pubDate>Mon, 01 Jan 2024 10:00:00 GMT</pubDate>
          <guid>https://example.com/articles/1</guid>
          {extra}
        </item>
      </channel>
    </rss>
    """


async def test_read_takes_the_summary_from_description():
    reader = make_reader(
        _single_item_feed(
            "<description>The pilot was rescued by a drone boat.</description>"
        )
    )

    [item] = await collect(reader)

    assert item.summary == "The pilot was rescued by a drone boat."


async def test_read_has_no_summary_when_the_item_has_none():
    reader = make_reader(_single_item_feed(""))

    [item] = await collect(reader)

    assert item.summary is None


async def test_read_strips_html_and_collapses_whitespace_in_the_summary():
    reader = make_reader(
        _single_item_feed(
            "<description><![CDATA[<p>The pilot  was <b>rescued</b>&amp;\n"
            "is safe.</p><img src='x.jpg'/>]]></description>"
        )
    )

    [item] = await collect(reader)

    assert item.summary == "The pilot was rescued & is safe."


async def test_read_falls_back_to_content_encoded_when_description_is_missing():
    reader = make_reader(
        _single_item_feed(
            "<content:encoded><![CDATA[<p>The pilot was rescued.</p>]]>"
            "</content:encoded>"
        )
    )

    [item] = await collect(reader)

    assert item.summary == "The pilot was rescued."


async def test_read_falls_back_to_content_encoded_when_description_is_empty():
    reader = make_reader(
        _single_item_feed(
            "<description><![CDATA[<img src='x.jpg'/>]]></description>"
            "<content:encoded>The pilot was rescued.</content:encoded>"
        )
    )

    [item] = await collect(reader)

    assert item.summary == "The pilot was rescued."


async def test_read_drops_a_summary_that_only_repeats_the_headline():
    reader = make_reader(
        _single_item_feed(
            "<description> jet goes down near  HORMUZ </description>",
            title="Jet goes down near Hormuz",
        )
    )

    [item] = await collect(reader)

    assert item.summary is None
