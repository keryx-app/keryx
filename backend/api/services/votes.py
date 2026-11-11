"""Business logic for casting and clearing a vote on a news entry.

The crud layer (`api/crud/votes.py`) will happily upsert or delete any vote;
this layer adds the rules the endpoints need:

- A no-op re-vote of the *same* type is rejected (`VoteAlreadyCastError` ->
  400). Switching upvote<->downvote is allowed and just updates the row.
  (Clients that want "click the active arrow to clear the vote" call
  `remove_vote` instead of re-`cast_vote`ing.)
- Casting or clearing a vote on a news entry id that doesn't exist is a
  `NewsEntryNotFoundError` (-> 404) rather than a foreign-key IntegrityError
  or a silent no-op.
"""

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.news import news_entry_exists
from api.crud.votes import VoteItem, delete_vote, select_vote, upsert_vote
from api.services.news import request_feed_cache_refresh
from infrastructure.models.user import VoteType

logger = logging.getLogger(__name__)


class NewsEntryNotFoundError(ValueError):
    def __init__(self, news_entry_id: str):
        self.news_entry_id = news_entry_id
        super().__init__(f"News entry not found: {news_entry_id}")


class VoteAlreadyCastError(ValueError):
    def __init__(self, vote_type: VoteType):
        self.vote_type = vote_type
        super().__init__(f"A {vote_type} for this news entry already exists")


async def cast_vote(
    user_id: uuid.UUID,
    news_entry_id: str,
    vote_type: VoteType,
    db: AsyncSession,
) -> VoteItem:
    if not await news_entry_exists(news_entry_id, db):
        raise NewsEntryNotFoundError(news_entry_id)

    existing = await select_vote(user_id, news_entry_id, db)
    if existing is not None and existing.vote_type == vote_type:
        raise VoteAlreadyCastError(vote_type)

    vote = await upsert_vote(user_id, news_entry_id, vote_type, db)
    await request_feed_cache_refresh(user_id)
    return vote


async def remove_vote(
    user_id: uuid.UUID,
    news_entry_id: str,
    db: AsyncSession,
) -> None:
    """Clears the user's vote on an entry (idempotent).

    404s an unknown entry for symmetry with `cast_vote`; otherwise deletes
    the vote row if there is one and returns quietly if there isn't.
    """
    if not await news_entry_exists(news_entry_id, db):
        raise NewsEntryNotFoundError(news_entry_id)

    await delete_vote(user_id, news_entry_id, db)
    await request_feed_cache_refresh(user_id)
