"""Unit tests for article content extraction
(api/domains/news/service/extraction.py).

The HTTP fetch is faked at the `httpx.AsyncClient` level -- no real network
call is made. `trafilatura.extract` is exercised for real (not mocked) in
the tests that check actual parsing behavior, since correctly parsing real
HTML is exactly what a new dependency like this needs to be trusted to do.
"""

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from api.domains.news.service.extraction import (
    TransientExtractionError,
    _fetch_html,
    extract_content_for_entry,
)

URL = "https://example.com/article"

ARTICLE_HTML = """
<html>
<head><title>Test</title></head>
<body>
<nav>Home | Sports | World</nav>
<article>
<h1>Local team wins championship</h1>
<p>The team secured a decisive victory on Sunday, capping off a
remarkable season in front of a sold-out crowd.</p>
<p>Coaches praised the squad's discipline throughout the campaign.</p>
</article>
<footer>Copyright 2026</footer>
</body>
</html>
"""


class FakeResponse:
    def __init__(self, status_code: int, text: str = ""):
        self.status_code = status_code
        self.text = text


class FakeAsyncClient:
    def __init__(
        self, response: FakeResponse | None = None, exc: Exception | None = None
    ):
        self._response = response
        self._exc = exc

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def get(self, url: str) -> FakeResponse:
        if self._exc is not None:
            raise self._exc
        assert self._response is not None
        return self._response


def patch_client(*, response=None, exc=None):
    return patch(
        "api.domains.news.service.extraction.httpx.AsyncClient",
        return_value=FakeAsyncClient(response=response, exc=exc),
    )


async def test_fetch_html_returns_body_on_200():
    with patch_client(response=FakeResponse(200, "<html>hi</html>")):
        html = await _fetch_html(URL)

    assert html == "<html>hi</html>"


async def test_fetch_html_returns_empty_string_on_403():
    with patch_client(response=FakeResponse(403)):
        html = await _fetch_html(URL)

    assert html == ""


async def test_fetch_html_returns_empty_string_on_404():
    with patch_client(response=FakeResponse(404)):
        html = await _fetch_html(URL)

    assert html == ""


async def test_fetch_html_raises_transient_error_on_429():
    with (
        patch_client(response=FakeResponse(429)),
        pytest.raises(TransientExtractionError),
    ):
        await _fetch_html(URL)


async def test_fetch_html_raises_transient_error_on_503():
    with (
        patch_client(response=FakeResponse(503)),
        pytest.raises(TransientExtractionError),
    ):
        await _fetch_html(URL)


async def test_fetch_html_raises_transient_error_on_transport_error():
    with (
        patch_client(exc=httpx.ConnectTimeout("timed out")),
        pytest.raises(TransientExtractionError),
    ):
        await _fetch_html(URL)


async def test_extract_content_for_entry_persists_extracted_text():
    with (
        patch_client(response=FakeResponse(200, ARTICLE_HTML)),
        patch(
            "api.domains.news.service.extraction.set_news_entry_content", AsyncMock()
        ) as mock_set,
    ):
        await extract_content_for_entry("entry-1", URL, "db-session")

    mock_set.assert_awaited_once()
    args = mock_set.await_args.args
    assert args[0] == "entry-1"
    assert "decisive victory" in args[1]
    assert args[2] == "db-session"


async def test_extract_content_for_entry_persists_none_when_blocked():
    with (
        patch_client(response=FakeResponse(403)),
        patch(
            "api.domains.news.service.extraction.set_news_entry_content", AsyncMock()
        ) as mock_set,
    ):
        await extract_content_for_entry("entry-1", URL, "db-session")

    mock_set.assert_awaited_once_with("entry-1", None, "db-session")


async def test_extract_content_for_entry_persists_none_when_unparsable():
    with (
        patch_client(response=FakeResponse(200, "<html><body></body></html>")),
        patch(
            "api.domains.news.service.extraction.set_news_entry_content", AsyncMock()
        ) as mock_set,
    ):
        await extract_content_for_entry("entry-1", URL, "db-session")

    mock_set.assert_awaited_once_with("entry-1", None, "db-session")


async def test_extract_content_propagates_transient_error_without_persisting():
    with (
        patch_client(response=FakeResponse(503)),
        patch(
            "api.domains.news.service.extraction.set_news_entry_content", AsyncMock()
        ) as mock_set,
        pytest.raises(TransientExtractionError),
    ):
        await extract_content_for_entry("entry-1", URL, "db-session")

    mock_set.assert_not_awaited()
