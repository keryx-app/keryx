"""Best-effort article content extraction for newly-ingested news entries.

Called once per entry from the Inngest function in `api.inngest.functions`
(`extract_news_content`) -- one entry per Inngest step, so a site that
blocks or times out only affects that entry's own step/retry, never the
rest of the batch. See
`docs/superpowers/specs/2026-09-16-article-content-extraction-design.md`.
"""

import logging

import httpx
import trafilatura
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import set_news_entry_content

logger = logging.getLogger(__name__)

_FETCH_TIMEOUT_SECONDS = 15.0
# Matches RssNewsReader's User-Agent (api/readers/rss_reader.py) -- some
# sites answer httpx's default `python-httpx/x.y` UA with a block that a
# normal browser UA sails through.
_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class TransientExtractionError(Exception):
    """A fetch failure that might succeed on retry: a timeout, a connection
    error, HTTP 429, or a 5xx. Raised (rather than swallowed) so the caller
    -- the Inngest step wrapping a single entry's extraction -- retries just
    that entry, via the function's `retries` setting. Any other failure (an
    explicit 4xx block, or a 2xx page trafilatura can't parse) is NOT
    retryable and must not raise this."""


async def _fetch_html(url: str) -> str:
    """Returns the page's HTML on a 2xx response, or "" for a permanent
    (non-retryable) failure. Raises `TransientExtractionError` for a
    retryable one (timeout/connection error, 429, 5xx)."""
    async with httpx.AsyncClient(
        timeout=_FETCH_TIMEOUT_SECONDS,
        follow_redirects=True,
        headers={"User-Agent": _USER_AGENT},
    ) as client:
        try:
            response = await client.get(url)
        except httpx.TransportError as exc:
            raise TransientExtractionError(f"transport error fetching {url}") from exc

    if response.status_code == 429 or response.status_code >= 500:
        raise TransientExtractionError(f"status {response.status_code} fetching {url}")
    if response.status_code >= 400:
        logger.info(
            "Content extraction blocked (status %d): %s", response.status_code, url
        )
        return ""
    return response.text


async def extract_content_for_entry(entry_id: str, url: str, db: AsyncSession) -> None:
    """Fetches `url`, extracts its main article text, and persists the
    result to `entry_id`'s `content` column -- `None` on any non-retryable
    failure (blocked, or fetched fine but unparsable)."""
    html = await _fetch_html(url)
    content = trafilatura.extract(html) if html else None
    if html and content is None:
        logger.info("Content extraction found no usable text: %s", url)
    await set_news_entry_content(entry_id, content, db)
