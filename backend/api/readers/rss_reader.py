import logging
from dataclasses import dataclass
from xml.etree import ElementTree
import httpx

from api.readers.reader import Reader

logger = logging.getLogger(__name__)


@dataclass
class RssNewsItem:
    title: str
    link: str
    pub_date: str
    external_id: str


class RssNewsReader(Reader):
    def __init__(self, url: str):
        self.url = url

    async def _fetch_file(self):
        async with httpx.AsyncClient() as client:
            response = await client.get(self.url)
            response.raise_for_status()
            return response.text

    def _parse_file(self, xml_content):
        tree = ElementTree.fromstring(xml_content)
        items = tree.findall(".//item")
        for item in items:
            try:
                title = item.find("title").text
                link = item.find("link").text
                pub_date = item.find("pubDate").text
                external_id = item.find("guid").text
                yield RssNewsItem(
                    title=title, link=link, pub_date=pub_date, external_id=external_id
                )
            except AttributeError:
                logger.warning(
                    "Skipping malformed RSS item: %s", ElementTree.tostring(item)
                )

    async def read(self):
        file = await self._fetch_file()
        for item in self._parse_file(file):
            yield item
