"""Unit tests for the story page rules (api/services/story_pages.py). Pure
assembly; the endpoint's data access is covered by integration tests."""

from datetime import UTC, datetime, timedelta

from api.crud.stories import (
    StoryPageArticleItem,
    StoryPageItem,
    StoryPageUpdateItem,
)
from api.services.story_pages import assemble_story_page

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


def article(id_, title="An article", hours_ago=1):
    return StoryPageArticleItem(
        id=id_,
        title=title,
        url=f"https://example.com/{id_}",
        date=NOW - timedelta(hours=hours_ago),
        publisher="Reuters",
        is_paywalled=False,
    )


def update(id_, *, headline=None, summary=None, failed_minutes_ago=None, day=20):
    return StoryPageUpdateItem(
        id=id_,
        headline=headline,
        summary=summary,
        summary_generated_at=NOW if summary else None,
        summary_failed_at=(
            NOW - timedelta(minutes=failed_minutes_ago)
            if failed_minutes_ago is not None
            else None
        ),
        first_entry_at=datetime(2026, 11, day, tzinfo=UTC),
        latest_entry_at=datetime(2026, 11, day, 6, tzinfo=UTC),
        articles=[article(f"{id_}-a", title=f"Newest article of {id_}")],
    )


def page(*updates, title="Lisbon transit strike"):
    return StoryPageItem(id="story-1", title=title, updates=list(updates))


def test_updates_keep_their_order_and_fall_back_to_their_article_title():
    story, _ = assemble_story_page(
        page(update("u1", headline="Strike announced"), update("u2", day=22)),
        bookmarked=set(),
        now=NOW,
    )

    assert story.title == "Lisbon transit strike"
    assert story.update_count == 2
    assert [u.headline for u in story.updates] == [
        "Strike announced",
        "Newest article of u2",
    ]
    assert story.merged_into is None


def test_an_untitled_story_takes_its_oldest_updates_headline():
    story, _ = assemble_story_page(
        page(update("u1", headline="Strike announced"), title=None), set(), NOW
    )

    assert story.title == "Strike announced"


def test_updates_without_a_summary_are_pending_and_requested():
    story, pending = assemble_story_page(
        page(
            update("written", summary="Done."),
            update("missing"),
            update("failed", failed_minutes_ago=5),
            update("retry", failed_minutes_ago=90),
        ),
        set(),
        NOW,
    )

    flags = {u.id: (u.summary, u.summary_pending) for u in story.updates}
    assert flags == {
        "written": ("Done.", False),
        "missing": (None, True),
        "failed": (None, False),
        "retry": (None, True),
    }
    assert pending == ["missing", "retry"]


def test_articles_carry_the_readers_bookmarks():
    story, _ = assemble_story_page(page(update("u1")), {"u1-a"}, NOW)

    [only] = story.updates[0].articles
    assert only.bookmarked is True
    assert only.publisher == "Reuters"
