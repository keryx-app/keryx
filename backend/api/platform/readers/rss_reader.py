import html
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from xml.etree import ElementTree as ET

import httpx

from api.platform.readers.dates import parse_pub_date
from api.platform.readers.reader import Reader

logger = logging.getLogger(__name__)

_CONTENT_ENCODED = "{http://purl.org/rss/1.0/modules/content/}encoded"
_HTML_TAG = re.compile(r"<[^>]+>")


def _plain_text(markup: str | None) -> str:
    """`markup` with HTML tags and entities removed and whitespace collapsed."""
    if not markup:
        return ""
    return " ".join(html.unescape(_HTML_TAG.sub(" ", markup)).split())


def _summary(item: ET.Element, title: str) -> str | None:
    """The item's summary: `<description>`, or `<content:encoded>` when that
    is missing or holds no text. `None` when neither has any text, or when it
    only repeats the headline."""
    summary = _plain_text(item.findtext("description")) or _plain_text(
        item.findtext(_CONTENT_ENCODED)
    )
    if not summary or summary.casefold() == _plain_text(title).casefold():
        return None
    return summary


@dataclass
class RssNewsItem:
    title: str
    link: str
    pub_date: datetime
    external_id: str
    summary: str | None = None


class RssNewsReader(Reader):
    _FETCH_TIMEOUT_SECONDS = 15.0
    # Some sources sit behind a CDN/WAF (e.g. europarl.europa.eu on
    # CloudFront) that answers httpx's default `python-httpx/x.y` User-Agent
    # with a 202 and an empty body, silently blocking ingestion. A normal
    # browser User-Agent is enough to be served the real feed. See KER-89.
    _USER_AGENT = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    def __init__(self, url: str):
        self.url = url

    async def _fetch_file(self):
        async with httpx.AsyncClient(
            timeout=self._FETCH_TIMEOUT_SECONDS,
            follow_redirects=True,
            headers={"User-Agent": self._USER_AGENT},
        ) as client:
            try:
                response = await client.get(self.url)
            except httpx.TransportError:
                logger.warning(
                    "This source file could not be fetched: %s", self.url, exc_info=True
                )
                return None
            if response.status_code != 200:
                logger.warning(
                    "This source file could not be fetched with response code %s: %s",
                    response.status_code,
                    self.url,
                )
                return None
            return response.text

    def _parse_file(self, xml_content):
        try:
            tree = ET.fromstring(xml_content)
        except ET.ParseError:
            logger.warning(
                "This source file could not be parsed as valid RSS/XML: %s", self.url
            )
            return
        items = tree.findall(".//item")
        for item in items:
            try:
                title = item.find("title").text
                link = item.find("link").text
                # `pubDate` is optional per the RSS 2.0 spec, and some real
                # feeds (e.g. formula1.com) omit it on every item. Treating
                # it as required silently dropped every item from those
                # feeds -- fall back to "now" instead so the item still gets
                # ingested, just without a precise published date.
                pub_date_el = item.find("pubDate")
                pub_date = (
                    parse_pub_date(pub_date_el.text)
                    if pub_date_el is not None
                    else datetime.now(UTC)
                )
                # `guid` is optional per the RSS 2.0 spec too, and some
                # feeds (e.g. bellingcat, intermittently) omit it. Treating
                # it as required silently dropped those items -- fall back to
                # the link, which is already required above and is a stable
                # unique identifier, so dedup still works. See KER-89.
                guid_el = item.find("guid")
                external_id = (
                    guid_el.text if guid_el is not None and guid_el.text else link
                )
                yield RssNewsItem(
                    title=title,
                    link=link,
                    pub_date=pub_date,
                    external_id=external_id,
                    summary=_summary(item, title),
                )
            except (AttributeError, ValueError):
                logger.warning("Skipping malformed RSS item: %s", ET.tostring(item))

    async def read(self):
        file = await self._fetch_file()
        if file is None:
            return
        for item in self._parse_file(file):
            yield item
