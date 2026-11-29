"""Unit tests for story-text requesting
(api/domains/ranking/service/story_texts.py): picking the updates readers' Top
stories show and sending one event for those needing text. The crud and
Inngest client are mocked.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from api.domains.ranking.service.story_texts import (
    find_story_ids_needing_text,
    request_story_texts,
)
from api.domains.stories.types import StoryTextRow

NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)


def existing(
    item_id: str = "story-1",
    summary: str | None = None,
    failed_minutes_ago: float | None = None,
) -> StoryTextRow:
    """The text columns of an existing update: no summary by default."""
    return StoryTextRow(
        item_id=item_id,
        headline=None,
        summary=summary,
        generated_at=NOW - timedelta(hours=5) if summary else None,
        failed_at=(
            NOW - timedelta(minutes=failed_minutes_ago)
            if failed_minutes_ago is not None
            else None
        ),
    )


async def test_find_keeps_only_top_story_updates_that_need_text():
    texts = {
        "new": existing("new"),
        "fresh": existing("fresh", summary="Done."),
        "doubled": existing("doubled", summary="Done."),
    }
    with (
        patch(
            "api.domains.ranking.service.story_texts.find_top_story_update_ids",
            AsyncMock(return_value=["doubled", "fresh", "new"]),
        ) as shown,
        patch(
            "api.domains.stories.service.texts.select_story_texts",
            AsyncMock(return_value=texts),
        ),
    ):
        ids = await find_story_ids_needing_text(["user-1"], "db", NOW)

    # A summary is written once, however many publishers join later.
    assert ids == ["new"]
    assert shown.await_args.args == (["user-1"], "db")


async def test_request_sends_one_event_when_stories_need_text():
    client = AsyncMock()
    with (
        patch(
            "api.domains.ranking.service.story_texts.find_story_ids_needing_text",
            AsyncMock(return_value=["a"]),
        ),
        patch(
            "api.domains.ranking.service.story_texts.get_inngest_client",
            return_value=client,
        ),
    ):
        await request_story_texts(["user-1"], AsyncMock(), NOW)

    [event] = client.send.await_args.args
    assert event.data["item_ids"] == ["a"]


async def test_request_sends_nothing_when_no_story_needs_text():
    client = AsyncMock()
    with (
        patch(
            "api.domains.ranking.service.story_texts.find_story_ids_needing_text",
            AsyncMock(return_value=[]),
        ),
        patch(
            "api.domains.ranking.service.story_texts.get_inngest_client",
            return_value=client,
        ),
    ):
        await request_story_texts(["user-1"], AsyncMock(), NOW)

    client.send.assert_not_awaited()


async def test_request_never_raises_and_rolls_back(caplog):
    db = AsyncMock()
    with patch(
        "api.domains.ranking.service.story_texts.find_story_ids_needing_text",
        AsyncMock(side_effect=RuntimeError("db down")),
    ):
        await request_story_texts(["user-1"], db, NOW)

    db.rollback.assert_awaited_once()
    assert "Failed to request story texts" in caplog.text
