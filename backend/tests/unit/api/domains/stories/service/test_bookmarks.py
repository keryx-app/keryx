"""Unit tests for api/domains/stories/service/bookmarks.py. The crud layer is
mocked; its real behaviour is covered by
tests/integration/api/domains/stories/crud/test_bookmarks.py, and the endpoints by
tests/integration/api/routers/test_story_bookmarks.py."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from api.domains.stories.service.bookmarks import (
    StoryNotFoundError,
    list_saved_stories_for_user,
    mark_saved_story_seen,
    save_story,
    unsave_story,
)
from api.domains.stories.types import StoryBookmarkItem

MODULE = "api.domains.stories.service.bookmarks"
NOW = datetime(2026, 11, 29, 12, 0, tzinfo=UTC)
BOOKMARK = StoryBookmarkItem(story_id="story-1", created_at=NOW, seen_at=NOW)


@pytest.fixture
def crud():
    mocks = {
        "story_exists": AsyncMock(return_value=True),
        "insert_story_bookmark": AsyncMock(return_value=BOOKMARK),
        "delete_story_bookmark": AsyncMock(),
        "update_story_bookmark_seen": AsyncMock(),
        "count_story_bookmarks_for_user": AsyncMock(return_value=7),
        "select_saved_stories": AsyncMock(return_value=[]),
    }
    patches = [patch(f"{MODULE}.{name}", mock) for name, mock in mocks.items()]
    for p in patches:
        p.start()
    yield mocks
    for p in patches:
        p.stop()


async def test_save_story_saves_an_existing_story(crud):
    assert await save_story("user-1", "story-1", "db") == BOOKMARK
    crud["insert_story_bookmark"].assert_awaited_once_with("user-1", "story-1", "db")


async def test_unsave_story_deletes_the_bookmark(crud):
    await unsave_story("user-1", "story-1", "db")
    crud["delete_story_bookmark"].assert_awaited_once_with("user-1", "story-1", "db")


async def test_mark_saved_story_seen_stamps_now(crud):
    await mark_saved_story_seen("user-1", "story-1", "db", now=NOW)
    crud["update_story_bookmark_seen"].assert_awaited_once_with(
        "user-1", "story-1", NOW, "db"
    )


@pytest.mark.parametrize(
    ("action", "crud_name"),
    [
        (save_story, "insert_story_bookmark"),
        (unsave_story, "delete_story_bookmark"),
        (mark_saved_story_seen, "update_story_bookmark_seen"),
    ],
)
async def test_an_unknown_story_is_not_found(crud, action, crud_name):
    crud["story_exists"].return_value = False

    with pytest.raises(StoryNotFoundError):
        await action("user-1", "missing", "db")
    crud[crud_name].assert_not_awaited()


async def test_list_saved_stories_returns_the_page_and_the_total(crud):
    items, total = await list_saved_stories_for_user("user-1", 20, 40, "db")

    assert (items, total) == ([], 7)
    crud["select_saved_stories"].assert_awaited_once_with("user-1", 20, 40, "db")
