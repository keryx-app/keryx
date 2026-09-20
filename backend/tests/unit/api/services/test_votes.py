"""Unit tests for `cast_vote` / `remove_vote` (api/services/votes.py).

These functions own the rules the crud layer doesn't: reject a no-op re-vote
of the same type, and 404 an unknown news entry -- plus, since this feature,
sending the event that tells `refresh-user-feed-cache`
(api.inngest.functions) to rebuild the acting user's feed cache in the
background. The crud layer and the Inngest client are mocked here; the crud
layer's real DB behaviour is covered by
`tests/integration/api/crud/test_votes.py`.

`_mock_inngest_client()` is used two ways: as a bare context manager (via
`_patches()`) for tests that don't care about the event itself, and inline
with its own local `mock_client` (the three `*_sends_feed_invalidated_event`
/ `*_succeeds_even_when_inngest_send_fails` tests) where the assertions need
to reach the mock directly -- `patch(...)` objects don't hand back the
object they were constructed with just by entering them as a bare context
manager, so those tests build `mock_client` themselves first.
"""

from unittest.mock import AsyncMock, Mock, patch

import pytest

from api.crud.votes import VoteItem
from api.services.votes import (
    NewsEntryNotFoundError,
    VoteAlreadyCastError,
    cast_vote,
    remove_vote,
)
from infrastructure.models.user import VoteType

ENTRY_ID = "entry-1"
USER_ID = "user-1"


def _mock_inngest_client():
    mock_client = Mock()
    mock_client.send = AsyncMock(return_value=["event-id"])
    return patch("api.services.votes.get_inngest_client", return_value=mock_client)


def _patches(*, exists=True, existing_vote=None, upsert_return=None):
    return (
        patch("api.services.votes.news_entry_exists", AsyncMock(return_value=exists)),
        patch("api.services.votes.select_vote", AsyncMock(return_value=existing_vote)),
        patch(
            "api.services.votes.upsert_vote",
            AsyncMock(
                return_value=upsert_return
                or VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.UPVOTE)
            ),
        ),
        _mock_inngest_client(),
    )


async def test_raises_not_found_when_entry_missing():
    exists_p, select_p, upsert_p, inngest_p = _patches(exists=False)
    with (
        exists_p,
        select_p,
        upsert_p as upsert_mock,
        inngest_p,
        pytest.raises(NewsEntryNotFoundError),
    ):
        await cast_vote(USER_ID, ENTRY_ID, VoteType.UPVOTE, "db")
    upsert_mock.assert_not_awaited()


async def test_raises_already_cast_when_same_vote_type_exists():
    existing = VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.UPVOTE)
    exists_p, select_p, upsert_p, inngest_p = _patches(existing_vote=existing)
    with (
        exists_p,
        select_p,
        upsert_p as upsert_mock,
        inngest_p,
        pytest.raises(VoteAlreadyCastError) as exc,
    ):
        await cast_vote(USER_ID, ENTRY_ID, VoteType.UPVOTE, "db")
    assert exc.value.vote_type == VoteType.UPVOTE
    upsert_mock.assert_not_awaited()


async def test_upserts_when_opposite_vote_exists():
    existing = VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.UPVOTE)
    downvoted = VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.DOWNVOTE)
    exists_p, select_p, upsert_p, inngest_p = _patches(
        existing_vote=existing, upsert_return=downvoted
    )
    with exists_p, select_p, upsert_p as upsert_mock, inngest_p:
        result = await cast_vote(USER_ID, ENTRY_ID, VoteType.DOWNVOTE, "db")
    assert result == downvoted
    upsert_mock.assert_awaited_once_with(USER_ID, ENTRY_ID, VoteType.DOWNVOTE, "db")


async def test_upserts_when_no_vote_exists():
    upvoted = VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.UPVOTE)
    exists_p, select_p, upsert_p, inngest_p = _patches(
        existing_vote=None, upsert_return=upvoted
    )
    with exists_p, select_p, upsert_p as upsert_mock, inngest_p:
        result = await cast_vote(USER_ID, ENTRY_ID, VoteType.UPVOTE, "db")
    assert result == upvoted
    upsert_mock.assert_awaited_once_with(USER_ID, ENTRY_ID, VoteType.UPVOTE, "db")


async def test_remove_vote_raises_not_found_when_entry_missing():
    with (
        patch("api.services.votes.news_entry_exists", AsyncMock(return_value=False)),
        patch("api.services.votes.delete_vote", AsyncMock()) as delete_mock,
        pytest.raises(NewsEntryNotFoundError),
    ):
        await remove_vote(USER_ID, ENTRY_ID, "db")
    delete_mock.assert_not_awaited()


async def test_remove_vote_deletes_when_entry_exists():
    with (
        patch("api.services.votes.news_entry_exists", AsyncMock(return_value=True)),
        patch("api.services.votes.delete_vote", AsyncMock()) as delete_mock,
        _mock_inngest_client(),
    ):
        await remove_vote(USER_ID, ENTRY_ID, "db")
    delete_mock.assert_awaited_once_with(USER_ID, ENTRY_ID, "db")


async def test_cast_vote_sends_feed_invalidated_event():
    upvoted = VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.UPVOTE)
    mock_client = Mock()
    mock_client.send = AsyncMock(return_value=["event-id"])
    with (
        patch("api.services.votes.news_entry_exists", AsyncMock(return_value=True)),
        patch("api.services.votes.select_vote", AsyncMock(return_value=None)),
        patch("api.services.votes.upsert_vote", AsyncMock(return_value=upvoted)),
        patch("api.services.votes.get_inngest_client", return_value=mock_client),
    ):
        await cast_vote(USER_ID, ENTRY_ID, VoteType.UPVOTE, "db")

    mock_client.send.assert_awaited_once()
    [sent_event] = mock_client.send.call_args.args
    assert sent_event.name == "news/user-feed.invalidated"
    assert sent_event.data == {"user_id": USER_ID}


async def test_remove_vote_sends_feed_invalidated_event():
    mock_client = Mock()
    mock_client.send = AsyncMock(return_value=["event-id"])
    with (
        patch("api.services.votes.news_entry_exists", AsyncMock(return_value=True)),
        patch("api.services.votes.delete_vote", AsyncMock()),
        patch("api.services.votes.get_inngest_client", return_value=mock_client),
    ):
        await remove_vote(USER_ID, ENTRY_ID, "db")

    mock_client.send.assert_awaited_once()
    [sent_event] = mock_client.send.call_args.args
    assert sent_event.name == "news/user-feed.invalidated"
    assert sent_event.data == {"user_id": USER_ID}


async def test_cast_vote_succeeds_even_when_inngest_send_fails():
    """Mirrors api.services.news.ingest_news_entries's same resilience
    rule: an unreachable Inngest must not fail the request itself."""
    upvoted = VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.UPVOTE)
    mock_client = Mock()
    mock_client.send = AsyncMock(side_effect=RuntimeError("connection refused"))
    with (
        patch("api.services.votes.news_entry_exists", AsyncMock(return_value=True)),
        patch("api.services.votes.select_vote", AsyncMock(return_value=None)),
        patch("api.services.votes.upsert_vote", AsyncMock(return_value=upvoted)),
        patch("api.services.votes.get_inngest_client", return_value=mock_client),
    ):
        result = await cast_vote(USER_ID, ENTRY_ID, VoteType.UPVOTE, "db")

    assert result == upvoted
