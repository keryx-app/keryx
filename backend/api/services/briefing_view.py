"""What the reader sees for each briefing item (KER-177). Pure functions, no
I/O. `api.services.briefings` loads the stored items and the live article
rows, and this module combines them.

Stored on the item and returned as is: tier, position, the new dot, `why`
and `matched`. Read live:

- headline and summary: the story's generated text (KER-185) when it has
  some. Otherwise the representative story's group title, or the article
  title for a standalone story, with no summary. `summary_pending` follows
  `api.services.story_text_rules.is_summary_pending`.
- tags: one chip per distinct tag, the representative's first, then by title.
- regions: `subject` regions across the item's articles, most articles
  first, then by name, at most MAX_REGION_CHIPS.
- publishers: up to MAX_PUBLISHER_NAMES distinct names, newest article
  first. `publisher_count` counts every distinct publisher.
- articles: all of them, newest first (ties by `entry_id`).
- new_article_count: articles dated after `since` (the previous open), or
  `None` when there was no previous open.
- is_paywalled: every article is paywalled.
- representative article: the newest non-paywalled article of the
  representative story (`item_id == candidate_id`), or its newest article
  if they are all paywalled. Its bookmark state is the item's.
- story (KER-227): when the item's update belongs to a story with two or
  more updates, the "part of a bigger story" marker. Its title is the
  story's title, or its oldest update's headline while it has none. It
  lists the MAX_EARLIER_UPDATES most recent updates that started before
  this one, newest first, and `update_count` counts every update, so the
  client can show "+N more". A single-update story has no marker.
- An item none of whose stories has articles any more is left out.
"""

from collections import Counter
from datetime import datetime

from pydantic import BaseModel

from api.crud.briefing_articles import RegionChipRow, StoryArticleRow
from api.crud.briefings import BriefingItemRow
from api.crud.stories import StoryOverviewItem
from api.crud.story_texts import StoryTextRow
from api.services.story_text_rules import is_summary_pending
from infrastructure.models.briefing import BriefingTier

MAX_PUBLISHER_NAMES = 3
MAX_REGION_CHIPS = 3
MAX_EARLIER_UPDATES = 2


class TagChip(BaseModel):
    id: str
    title: str


class RegionChip(BaseModel):
    id: str
    name: str


class MatchedView(BaseModel):
    tags: list[str]
    regions: list[str]
    entities: list[str]


class BriefingArticle(BaseModel):
    entry_id: str
    title: str
    url: str
    date: datetime
    publisher: str
    is_paywalled: bool


class StoryUpdateView(BaseModel):
    id: str
    headline: str
    date: datetime


class StoryMarkerView(BaseModel):
    id: str
    title: str
    update_count: int
    earlier_updates: list[StoryUpdateView]


class BriefingItemView(BaseModel):
    candidate_id: str
    tier: BriefingTier
    position: int
    headline: str
    summary: str | None
    summary_pending: bool
    tags: list[TagChip]
    regions: list[RegionChip]
    is_new: bool
    why: str | None
    matched: MatchedView
    publishers: list[str]
    publisher_count: int
    articles: list[BriefingArticle]
    new_article_count: int | None
    is_paywalled: bool
    bookmarked: bool
    representative_entry_id: str
    story: StoryMarkerView | None = None


def story_marker(
    update_id: str, overview: StoryOverviewItem | None
) -> StoryMarkerView | None:
    """See the module docstring."""
    if overview is None or len(overview.updates) < 2:
        return None
    current = next((u for u in overview.updates if u.id == update_id), None)
    if current is None:
        return None
    earlier = [
        u
        for u in overview.updates
        if u.id != update_id
        and (u.first_entry_at, u.id) < (current.first_entry_at, current.id)
    ]
    return StoryMarkerView(
        id=overview.story_id,
        title=overview.title or overview.updates[0].headline,
        update_count=len(overview.updates),
        earlier_updates=[
            StoryUpdateView(id=u.id, headline=u.headline, date=u.first_entry_at)
            for u in reversed(earlier[-MAX_EARLIER_UPDATES:])
        ],
    )


def representative_article(
    candidate_id: str, articles: list[StoryArticleRow]
) -> StoryArticleRow:
    story = [a for a in articles if a.item_id == candidate_id] or articles
    free = [a for a in story if not a.is_paywalled]
    return (free or story)[0]


def tag_chips(rep: StoryArticleRow, articles: list[StoryArticleRow]) -> list[TagChip]:
    others = {
        a.tag_id: TagChip(id=a.tag_id, title=a.tag_title)
        for a in articles
        if a.tag_id != rep.tag_id
    }
    return [
        TagChip(id=rep.tag_id, title=rep.tag_title),
        *sorted(others.values(), key=lambda tag: tag.title),
    ]


def region_chips(
    articles: list[StoryArticleRow], subject_regions: dict[str, list[RegionChipRow]]
) -> list[RegionChip]:
    counts: Counter[str] = Counter()
    names: dict[str, str] = {}
    for a in articles:
        for region in subject_regions.get(a.entry_id, []):
            counts[region.id] += 1
            names[region.id] = region.name
    ranked = sorted(
        counts, key=lambda region_id: (-counts[region_id], names[region_id])
    )
    return [
        RegionChip(id=region_id, name=names[region_id])
        for region_id in ranked[:MAX_REGION_CHIPS]
    ]


def publisher_names(articles: list[StoryArticleRow]) -> tuple[list[str], int]:
    names: dict[str, str] = {}
    for a in articles:
        names.setdefault(a.source_id, a.source_name)
    return list(names.values())[:MAX_PUBLISHER_NAMES], len(names)


def assemble_briefing_items(
    items: list[BriefingItemRow],
    articles: list[StoryArticleRow],
    subject_regions: dict[str, list[RegionChipRow]],
    bookmarked_entry_ids: set[str],
    since: datetime | None,
    texts: dict[str, StoryTextRow],
    stories: dict[str, StoryOverviewItem] | None = None,
) -> list[BriefingItemView]:
    """See the module docstring. Keeps the order of `items`."""
    by_story: dict[str, list[StoryArticleRow]] = {}
    for a in articles:
        by_story.setdefault(a.item_id, []).append(a)

    views = []
    for item in items:
        own = [a for item_id in item.merged_item_ids for a in by_story.get(item_id, [])]
        if not own:
            continue
        own.sort(key=lambda a: (-a.date.timestamp(), a.entry_id))
        rep = representative_article(item.candidate_id, own)
        publishers, publisher_count = publisher_names(own)
        text = texts.get(item.candidate_id)
        views.append(
            BriefingItemView(
                candidate_id=item.candidate_id,
                tier=item.tier,
                position=item.position,
                headline=(text.headline if text else None) or rep.headline or rep.title,
                summary=text.summary if text else None,
                summary_pending=is_summary_pending(item.tier, text),
                tags=tag_chips(rep, own),
                regions=region_chips(own, subject_regions),
                is_new=item.is_new,
                why=item.why,
                matched=MatchedView.model_validate(item.matched),
                publishers=publishers,
                publisher_count=publisher_count,
                articles=[
                    BriefingArticle(
                        entry_id=a.entry_id,
                        title=a.title,
                        url=a.url,
                        date=a.date,
                        publisher=a.source_name,
                        is_paywalled=a.is_paywalled,
                    )
                    for a in own
                ],
                new_article_count=(
                    sum(1 for a in own if a.date > since) if since is not None else None
                ),
                is_paywalled=all(a.is_paywalled for a in own),
                bookmarked=rep.entry_id in bookmarked_entry_ids,
                representative_entry_id=rep.entry_id,
                story=story_marker(
                    item.candidate_id, (stories or {}).get(item.candidate_id)
                ),
            )
        )
    return views
