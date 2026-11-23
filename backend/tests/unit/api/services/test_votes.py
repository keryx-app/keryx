"""Unit tests for `cast_vote` / `remove_vote` (api/services/votes.py).

These functions own the rules the crud layer doesn't: reject a no-op re-vote
of the same type, and 404 an unknown news entry. They no longer refresh
rankings (KER-187). The crud layer is mocked here; its real DB behaviour is
covered by `tests/integration/api/crud/test_votes.py`.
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
    )


async def test_raises_not_found_when_entry_missing():
    exists_p, select_p, upsert_p = _patches(exists=False)
    with (
        exists_p,
        select_p,
        upsert_p as upsert_mock,
        pytest.raises(NewsEntryNotFoundError),
    ):
        await cast_vote(USER_ID, ENTRY_ID, VoteType.UPVOTE, "db")
    upsert_mock.assert_not_awaited()


async def test_raises_already_cast_when_same_vote_type_exists():
    existing = VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.UPVOTE)
    exists_p, select_p, upsert_p = _patches(existing_vote=existing)
    with (
        exists_p,
        select_p,
        upsert_p as upsert_mock,
        pytest.raises(VoteAlreadyCastError) as exc,
    ):
        await cast_vote(USER_ID, ENTRY_ID, VoteType.UPVOTE, "db")
    assert exc.value.vote_type == VoteType.UPVOTE
    upsert_mock.assert_not_awaited()


async def test_upserts_when_opposite_vote_exists():
    existing = VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.UPVOTE)
    downvoted = VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.DOWNVOTE)
    exists_p, select_p, upsert_p = _patches(
        existing_vote=existing, upsert_return=downvoted
    )
    with exists_p, select_p, upsert_p as upsert_mock:
        result = await cast_vote(USER_ID, ENTRY_ID, VoteType.DOWNVOTE, "db")
    assert result == downvoted
    upsert_mock.assert_awaited_once_with(USER_ID, ENTRY_ID, VoteType.DOWNVOTE, "db")


async def test_upserts_when_no_vote_exists():
    upvoted = VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.UPVOTE)
    exists_p, select_p, upsert_p = _patches(existing_vote=None, upsert_return=upvoted)
    with exists_p, select_p, upsert_p as upsert_mock:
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
    ):
        await remove_vote(USER_ID, ENTRY_ID, "db")
    delete_mock.assert_awaited_once_with(USER_ID, ENTRY_ID, "db")


async def test_cast_vote_does_not_refresh_rankings():
    """Votes no longer affect ranking (KER-187), so casting one sends no
    event."""
    upvoted = VoteItem(news_entry_id=ENTRY_ID, vote_type=VoteType.UPVOTE)
    mock_client = Mock()
    mock_client.send = AsyncMock()
    with (
        patch("api.services.votes.news_entry_exists", AsyncMock(return_value=True)),
        patch("api.services.votes.select_vote", AsyncMock(return_value=None)),
        patch("api.services.votes.upsert_vote", AsyncMock(return_value=upvoted)),
        patch("api.services.news.get_inngest_client", return_value=mock_client),
    ):
        result = await cast_vote(USER_ID, ENTRY_ID, VoteType.UPVOTE, "db")

    assert result == upvoted
    mock_client.send.assert_not_awaited()


async def test_remove_vote_does_not_refresh_rankings():
    mock_client = Mock()
    mock_client.send = AsyncMock()
    with (
        patch("api.services.votes.news_entry_exists", AsyncMock(return_value=True)),
        patch("api.services.votes.delete_vote", AsyncMock()),
        patch("api.services.news.get_inngest_client", return_value=mock_client),
    ):
        await remove_vote(USER_ID, ENTRY_ID, "db")

    mock_client.send.assert_not_awaited()
