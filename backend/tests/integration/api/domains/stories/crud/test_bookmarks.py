"""Integration tests for `api/domains/stories/crud/bookmarks.py`, and for how story
merges and article moves in `api/domains/stories/crud/updates.py` carry bookmarks along.
The upserts, the unique constraint and the cascades only run for real, so
these hit Postgres."""

from datetime import UTC, datetime

from sqlalchemy import select

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.stories.crud.bookmarks import (
    count_story_bookmarks_for_user,
    delete_story_bookmark,
    insert_story_bookmark,
    select_bookmarked_story_ids_for_stories,
    select_saved_stories,
    select_story_bookmark,
    update_story_bookmark_seen,
)
from api.domains.stories.crud.updates import (
    add_entries_to_story_update,
    delete_stories_by_tag_id,
    insert_story_update,
    insert_update_into_story,
    merge_stories,
    update_story_title,
    upsert_standalone_story_update,
)
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import FeedType
from infrastructure.models.user import StoryBookmark


def _day(day: int) -> datetime:
    return datetime(2026, 11, day, tzinfo=UTC)


async def _seed_entries(db, days: list[int]) -> tuple[str, list[str]]:
    """One tagged entry per day in `days` (published 2026-11-<day>, titled
    "Article from day <day>"). Returns `(tag_id, entry_ids)`."""
    category = await insert_tag_category("Politics category", db)
    tag = await insert_tag("Politics", category.id, db)
    source = await insert_news_source("Politics source", False, db)
    feed = await insert_news_feed(
        "Politics feed", "https://example.com/feed.xml", FeedType.RSS, source.id, db
    )
    await insert_news_entries(
        [
            NewsItem(
                title=f"Article from day {day}",
                link=f"https://example.com/{day}",
                pub_date=f"2026-11-{day:02d}T00:00:00Z",
                external_id=f"ext-{day}",
            )
            for day in days
        ],
        feed.id,
        db,
    )
    entry_ids = []
    for day in days:
        [entry_id] = await select_news_entry_ids_by_external_ids([f"ext-{day}"], db)
        await set_news_entry_tag(entry_id, tag.id, db)
        entry_ids.append(entry_id)
    return tag.id, entry_ids


async def _bookmark_rows(db) -> list[StoryBookmark]:
    db.expire_all()
    return list((await db.execute(select(StoryBookmark))).scalars().all())


async def test_insert_story_bookmark_saves_the_story(db_session, test_user):
    tag_id, entries = await _seed_entries(db_session, [1])
    story_id = await insert_story_update("Talks", tag_id, entries, db_session)

    item = await insert_story_bookmark(test_user.id, story_id, db_session)

    assert item.story_id == story_id
    assert item.seen_at == item.created_at
    assert await select_story_bookmark(test_user.id, story_id, db_session) == item


async def test_insert_story_bookmark_again_keeps_the_existing_row(
    db_session, test_user
):
    tag_id, entries = await _seed_entries(db_session, [1])
    story_id = await insert_story_update("Talks", tag_id, entries, db_session)
    first = await insert_story_bookmark(test_user.id, story_id, db_session)
    await update_story_bookmark_seen(test_user.id, story_id, _day(20), db_session)

    second = await insert_story_bookmark(test_user.id, story_id, db_session)

    assert second.created_at == first.created_at
    assert second.seen_at == _day(20)
    assert await count_story_bookmarks_for_user(test_user.id, db_session) == 1


async def test_delete_story_bookmark_removes_it_and_is_idempotent(
    db_session, test_user
):
    tag_id, entries = await _seed_entries(db_session, [1])
    story_id = await insert_story_update("Talks", tag_id, entries, db_session)
    await insert_story_bookmark(test_user.id, story_id, db_session)

    await delete_story_bookmark(test_user.id, story_id, db_session)
    await delete_story_bookmark(test_user.id, story_id, db_session)

    assert await select_story_bookmark(test_user.id, story_id, db_session) is None


async def test_update_story_bookmark_seen_ignores_unsaved_stories(
    db_session, test_user
):
    tag_id, entries = await _seed_entries(db_session, [1])
    story_id = await insert_story_update("Talks", tag_id, entries, db_session)

    await update_story_bookmark_seen(test_user.id, story_id, _day(20), db_session)

    assert await _bookmark_rows(db_session) == []


async def test_select_bookmarked_story_ids_for_stories_is_the_readers_subset(
    db_session, test_user, superuser
):
    tag_id, entries = await _seed_entries(db_session, [1, 2, 3])
    saved, unsaved, others = [
        await insert_story_update(f"Story {i}", tag_id, [entry], db_session)
        for i, entry in enumerate(entries)
    ]
    await insert_story_bookmark(test_user.id, saved, db_session)
    await insert_story_bookmark(superuser.id, others, db_session)

    result = await select_bookmarked_story_ids_for_stories(
        test_user.id, [saved, unsaved, others], db_session
    )

    assert result == {saved}
    assert (
        await select_bookmarked_story_ids_for_stories(test_user.id, [], db_session)
        == set()
    )


async def test_select_saved_stories_lists_the_most_recently_active_first(
    db_session, test_user, superuser
):
    tag_id, entries = await _seed_entries(db_session, [1, 2, 3, 5, 6])
    # A titled story with two updates, last active on day 6.
    arc = await insert_story_update("Talks open", tag_id, entries[:2], db_session)
    await insert_update_into_story(arc, "Talks stall", tag_id, entries[3:], db_session)
    await update_story_title(arc, "Ceasefire talks", db_session)
    # An untitled one-update story, last active on day 3.
    lone = await insert_story_update("Summit called", tag_id, [entries[2]], db_session)
    await insert_story_bookmark(test_user.id, lone, db_session)
    await insert_story_bookmark(test_user.id, arc, db_session)
    await insert_story_bookmark(superuser.id, arc, db_session)
    # Opened on day 4: the arc's second update (from day 5) is new since.
    await update_story_bookmark_seen(test_user.id, arc, _day(4), db_session)
    await update_story_bookmark_seen(test_user.id, lone, _day(4), db_session)

    items = await select_saved_stories(test_user.id, 10, 0, db_session)

    assert [(i.id, i.title, i.latest_headline) for i in items] == [
        (arc, "Ceasefire talks", "Talks stall"),
        (lone, "Summit called", "Summit called"),
    ]
    assert [(i.update_count, i.latest_entry_at) for i in items] == [
        (2, _day(6)),
        (1, _day(3)),
    ]
    assert [i.has_new_update for i in items] == [True, False]
    assert await count_story_bookmarks_for_user(test_user.id, db_session) == 2


async def test_select_saved_stories_pages_and_falls_back_to_article_titles(
    db_session, test_user
):
    tag_id, entries = await _seed_entries(db_session, [1, 2])
    for entry in entries:
        # A standalone story has no headline, so its article's title shows.
        await upsert_standalone_story_update(entry, tag_id, db_session)
        await insert_story_bookmark(test_user.id, entry, db_session)

    first = await select_saved_stories(test_user.id, 1, 0, db_session)
    second = await select_saved_stories(test_user.id, 1, 1, db_session)

    assert [(i.id, i.title) for i in first] == [(entries[1], "Article from day 2")]
    assert [(i.id, i.latest_headline) for i in second] == [
        (entries[0], "Article from day 1")
    ]


async def test_merge_moves_bookmarks_to_the_surviving_story(
    db_session, test_user, superuser
):
    tag_id, entries = await _seed_entries(db_session, [1, 2, 3, 4])
    surviving = await insert_story_update("A", tag_id, entries[:2], db_session)
    absorbed = await insert_story_update("B", tag_id, entries[2:], db_session)
    await insert_story_bookmark(test_user.id, absorbed, db_session)
    await update_story_bookmark_seen(test_user.id, absorbed, _day(3), db_session)
    await insert_story_bookmark(superuser.id, surviving, db_session)
    reader_id, other_id = test_user.id, superuser.id

    await merge_stories(surviving, [absorbed], db_session)

    rows = {row.user_id: row for row in await _bookmark_rows(db_session)}
    assert {user_id: row.story_id for user_id, row in rows.items()} == {
        reader_id: surviving,
        other_id: surviving,
    }
    assert rows[reader_id].seen_at == _day(3)


async def test_merge_keeps_one_bookmark_with_the_earliest_dates(db_session, test_user):
    tag_id, entries = await _seed_entries(db_session, [1, 2, 3, 4])
    surviving = await insert_story_update("A", tag_id, entries[:2], db_session)
    absorbed = await insert_story_update("B", tag_id, entries[2:], db_session)
    await insert_story_bookmark(test_user.id, surviving, db_session)
    await insert_story_bookmark(test_user.id, absorbed, db_session)
    await update_story_bookmark_seen(test_user.id, surviving, _day(20), db_session)
    await update_story_bookmark_seen(test_user.id, absorbed, _day(10), db_session)
    surviving_saved_at = (
        await select_story_bookmark(test_user.id, surviving, db_session)
    ).created_at

    await merge_stories(surviving, [absorbed], db_session)

    [row] = await _bookmark_rows(db_session)
    assert row.story_id == surviving
    assert row.created_at == surviving_saved_at
    assert row.seen_at == _day(10)


async def test_a_lone_story_joining_another_keeps_its_bookmark(db_session, test_user):
    tag_id, entries = await _seed_entries(db_session, [1, 2, 3])
    target = await insert_story_update("Talks", tag_id, entries[:2], db_session)
    await upsert_standalone_story_update(entries[2], tag_id, db_session)
    lone = entries[2]
    await insert_story_bookmark(test_user.id, lone, db_session)

    # Grouping matched the lone article: it joins the target's latest
    # update, and its own story is deleted as empty.
    await add_entries_to_story_update(target, [entries[2]], db_session)

    [row] = await _bookmark_rows(db_session)
    assert row.story_id == target


async def test_a_story_deleted_outright_takes_its_bookmarks(db_session, test_user):
    tag_id, entries = await _seed_entries(db_session, [1])
    story_id = await insert_story_update("Talks", tag_id, entries, db_session)
    await insert_story_bookmark(test_user.id, story_id, db_session)

    await delete_stories_by_tag_id(tag_id, db_session)

    assert await _bookmark_rows(db_session) == []
