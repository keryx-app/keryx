"""Integration tests for `select_tag_counts_for_user_feed`
(api/domains/ranking/crud/user_feed.py) -- the query backing `GET /news/tags`'s
topic-filter
pill row.

Run against real Postgres (see tests/integration/conftest.py and
tests/integration/api/conftest.py for the persisted `test_user` fixture).
Unlike test_user_feed.py's plain-string-id tests, these need real
`StoryUpdate`/`NewsEntryModel`/`Tag` rows, since the function under test
resolves each cached `story_update_id` against those tables to find its tag.

`insert_news_entries` returns the `NewsItem` objects it was given (no `.id`
-- see its signature in api/domains/ranking/crud/feed.py), not DB rows, so every test
here
re-looks-up each entry's real id by `external_id` via
`select_news_entry_ids_by_external_ids`, the same convention
`tests/integration/api/routers/test_news.py`'s `tag_news_entry` fixture
uses. `NewsItem.pub_date` is a required `datetime` (not optional), so a
real ISO string is passed even though these tests don't care about dates.
"""

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.ranking.crud.user_feed import (
    replace_user_feed_cache,
    select_tag_counts_for_user_feed,
)
from api.domains.stories.crud.updates import (
    insert_missing_story_updates,
    insert_story_update,
)
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import FeedType

_PUB_DATE = "2024-01-01T10:00:00Z"


async def _entry_id(external_id: str, db_session) -> str:
    [entry_id] = await select_news_entry_ids_by_external_ids([external_id], db_session)
    return entry_id


async def test_select_tag_counts_counts_a_group_item_as_one_item_for_its_tag(
    db_session, test_user
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Sports", db_session)
    football_tag = await insert_tag("Football", category.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-1",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date=_PUB_DATE,
                external_id="ext-2",
            ),
        ],
        source.id,
        db_session,
    )
    entry_1_id = await _entry_id("ext-1", db_session)
    entry_2_id = await _entry_id("ext-2", db_session)
    await set_news_entry_tag(entry_1_id, football_tag.id, db_session)
    await set_news_entry_tag(entry_2_id, football_tag.id, db_session)
    group_id = await insert_story_update(
        "Shared story", football_tag.id, [entry_1_id, entry_2_id], db_session
    )
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, [group_id], db_session)

    result = await select_tag_counts_for_user_feed(test_user.id, db_session)

    assert [(tag.id, count) for tag, count in result] == [(football_tag.id, 1)]


async def test_select_tag_counts_counts_standalone_entries_individually(
    db_session, test_user
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Technology", db_session)
    ai_tag = await insert_tag("AI", category.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-1",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date=_PUB_DATE,
                external_id="ext-2",
            ),
        ],
        source.id,
        db_session,
    )
    entry_1_id = await _entry_id("ext-1", db_session)
    entry_2_id = await _entry_id("ext-2", db_session)
    await set_news_entry_tag(entry_1_id, ai_tag.id, db_session)
    await set_news_entry_tag(entry_2_id, ai_tag.id, db_session)
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, [entry_1_id, entry_2_id], db_session)

    result = await select_tag_counts_for_user_feed(test_user.id, db_session)

    assert [(tag.id, count) for tag, count in result] == [(ai_tag.id, 2)]


async def test_select_tag_counts_excludes_untagged_entries(db_session, test_user):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Untagged",
                link="https://example.com/untagged",
                pub_date=_PUB_DATE,
                external_id="ext-untagged",
            )
        ],
        source.id,
        db_session,
    )
    entry_id = await _entry_id("ext-untagged", db_session)
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, [entry_id], db_session)

    result = await select_tag_counts_for_user_feed(test_user.id, db_session)

    assert result == []


async def test_select_tag_counts_orders_by_frequency_descending(db_session, test_user):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    sports = await insert_tag_category("Sports", db_session)
    football_tag = await insert_tag("Football", sports.id, db_session)
    tech = await insert_tag_category("Technology", db_session)
    ai_tag = await insert_tag("AI", tech.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-a",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date=_PUB_DATE,
                external_id="ext-b",
            ),
            NewsItem(
                title="C",
                link="https://example.com/c",
                pub_date=_PUB_DATE,
                external_id="ext-c",
            ),
        ],
        source.id,
        db_session,
    )
    football_entry_id = await _entry_id("ext-a", db_session)
    ai_entry_1_id = await _entry_id("ext-b", db_session)
    ai_entry_2_id = await _entry_id("ext-c", db_session)
    await set_news_entry_tag(football_entry_id, football_tag.id, db_session)
    await set_news_entry_tag(ai_entry_1_id, ai_tag.id, db_session)
    await set_news_entry_tag(ai_entry_2_id, ai_tag.id, db_session)
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(
        test_user.id, [football_entry_id, ai_entry_1_id, ai_entry_2_id], db_session
    )

    result = await select_tag_counts_for_user_feed(test_user.id, db_session)

    assert [(tag.id, count) for tag, count in result] == [
        (ai_tag.id, 2),
        (football_tag.id, 1),
    ]


async def test_select_tag_counts_eager_loads_category(db_session, test_user):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    category = await insert_tag_category("Sports", db_session)
    football_tag = await insert_tag("Football", category.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-a",
            )
        ],
        source.id,
        db_session,
    )
    entry_id = await _entry_id("ext-a", db_session)
    await set_news_entry_tag(entry_id, football_tag.id, db_session)
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(test_user.id, [entry_id], db_session)

    [(tag, _count)] = await select_tag_counts_for_user_feed(test_user.id, db_session)

    assert tag.category.name == "Sports"


async def test_select_tag_counts_only_counts_items_within_the_rank_window(
    db_session, test_user
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    sports = await insert_tag_category("Sports", db_session)
    football_tag = await insert_tag("Football", sports.id, db_session)
    tech = await insert_tag_category("Technology", db_session)
    ai_tag = await insert_tag("AI", tech.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-a",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date=_PUB_DATE,
                external_id="ext-b",
            ),
            NewsItem(
                title="C",
                link="https://example.com/c",
                pub_date=_PUB_DATE,
                external_id="ext-c",
            ),
        ],
        source.id,
        db_session,
    )
    football_entry_id = await _entry_id("ext-a", db_session)
    ai_entry_1_id = await _entry_id("ext-b", db_session)
    ai_entry_2_id = await _entry_id("ext-c", db_session)
    await set_news_entry_tag(football_entry_id, football_tag.id, db_session)
    await set_news_entry_tag(ai_entry_1_id, ai_tag.id, db_session)
    await set_news_entry_tag(ai_entry_2_id, ai_tag.id, db_session)
    # Ranks: football=0, ai=1, ai=2. A window of 2 sees football once and
    # AI once -- the AI entry at rank 2 falls outside it.
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(
        test_user.id, [football_entry_id, ai_entry_1_id, ai_entry_2_id], db_session
    )

    result = await select_tag_counts_for_user_feed(test_user.id, db_session, window=2)

    assert [(tag.id, count) for tag, count in result] == [
        (ai_tag.id, 1),
        (football_tag.id, 1),
    ]


async def test_select_tag_counts_excludes_tags_only_present_beyond_the_window(
    db_session, test_user
):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    sports = await insert_tag_category("Sports", db_session)
    football_tag = await insert_tag("Football", sports.id, db_session)
    tech = await insert_tag_category("Technology", db_session)
    ai_tag = await insert_tag("AI", tech.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-a",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date=_PUB_DATE,
                external_id="ext-b",
            ),
        ],
        source.id,
        db_session,
    )
    football_entry_id = await _entry_id("ext-a", db_session)
    ai_entry_id = await _entry_id("ext-b", db_session)
    await set_news_entry_tag(football_entry_id, football_tag.id, db_session)
    await set_news_entry_tag(ai_entry_id, ai_tag.id, db_session)
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(
        test_user.id, [football_entry_id, ai_entry_id], db_session
    )

    result = await select_tag_counts_for_user_feed(test_user.id, db_session, window=1)

    assert [(tag.id, count) for tag, count in result] == [(football_tag.id, 1)]


async def test_select_tag_counts_breaks_ties_by_title_ascending(db_session, test_user):
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    sports = await insert_tag_category("Sports", db_session)
    tennis_tag = await insert_tag("Tennis", sports.id, db_session)
    basketball_tag = await insert_tag("Basketball", sports.id, db_session)
    await insert_news_entries(
        [
            NewsItem(
                title="A",
                link="https://example.com/a",
                pub_date=_PUB_DATE,
                external_id="ext-a",
            ),
            NewsItem(
                title="B",
                link="https://example.com/b",
                pub_date=_PUB_DATE,
                external_id="ext-b",
            ),
        ],
        source.id,
        db_session,
    )
    tennis_entry_id = await _entry_id("ext-a", db_session)
    basketball_entry_id = await _entry_id("ext-b", db_session)
    await set_news_entry_tag(tennis_entry_id, tennis_tag.id, db_session)
    await set_news_entry_tag(basketball_entry_id, basketball_tag.id, db_session)
    # Tennis is ranked first in the feed, but both have count 1, so the
    # title tie-break puts Basketball first.
    await insert_missing_story_updates(db_session)
    await replace_user_feed_cache(
        test_user.id, [tennis_entry_id, basketball_entry_id], db_session
    )

    result = await select_tag_counts_for_user_feed(test_user.id, db_session)

    assert [(tag.id, count) for tag, count in result] == [
        (basketball_tag.id, 1),
        (tennis_tag.id, 1),
    ]
