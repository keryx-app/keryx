"""Data-access layer for the `votes` table.

At most one row per `(user_id, news_entry_id)` (the
`uq_votes_user_id_news_entry_id` constraint), so `upsert_vote` uses
`ON CONFLICT ... DO UPDATE` to converge a repeated call on the same
single-row end state -- matching the retry-safe delete-then-insert style of
`set_news_entry_tag` in `api/crud/tags.py`.
"""

import logging
import uuid

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.user import Vote, VoteType

logger = logging.getLogger(__name__)


class VoteItem(BaseModel):
    class Config:
        from_attributes = True

    news_entry_id: str
    vote_type: VoteType


async def select_vote(
    user_id: uuid.UUID, news_entry_id: str, db: AsyncSession
) -> VoteItem | None:
    """The user's current vote on one entry, or `None` if they have not voted."""
    stmt = select(Vote).where(
        Vote.user_id == user_id, Vote.news_entry_id == news_entry_id
    )
    result = await db.execute(stmt)
    row = result.fetchone()
    return VoteItem.model_validate(row[0]) if row else None


async def select_votes_for_entries(
    user_id: uuid.UUID, news_entry_ids: list[str], db: AsyncSession
) -> dict[str, VoteType]:
    """`{news_entry_id: vote_type}` for the user's votes among the given
    entries. Entries the user has not voted on are simply absent from the
    dict. No-ops to `{}` on an empty id list, like the other bulk-id
    functions in `api/crud/news.py`.
    """
    if not news_entry_ids:
        return {}
    stmt = select(Vote.news_entry_id, Vote.vote_type).where(
        Vote.user_id == user_id, Vote.news_entry_id.in_(news_entry_ids)
    )
    result = await db.execute(stmt)
    return {row.news_entry_id: row.vote_type for row in result}


async def upsert_vote(
    user_id: uuid.UUID, news_entry_id: str, vote_type: VoteType, db: AsyncSession
) -> VoteItem:
    """Insert the user's vote, or update `vote_type` on the existing row.

    Callers that need to reject a no-op re-vote (same `vote_type` already
    stored) must check with `select_vote` first -- this function always
    succeeds.
    """
    stmt = (
        insert(Vote)
        .values(user_id=user_id, news_entry_id=news_entry_id, vote_type=vote_type)
        .on_conflict_do_update(
            constraint="uq_votes_user_id_news_entry_id",
            set_={"vote_type": vote_type},
        )
        .returning(Vote)
    )
    result = await db.execute(stmt)
    await db.commit()
    return VoteItem.model_validate(result.fetchone()[0])


async def delete_vote(user_id: uuid.UUID, news_entry_id: str, db: AsyncSession) -> None:
    """Removes the user's vote on one entry.

    Idempotent: a no-op when the user has not voted, so a retried DELETE
    converges on the same "no row" end state.
    """
    await db.execute(
        delete(Vote).where(Vote.user_id == user_id, Vote.news_entry_id == news_entry_id)
    )
    await db.commit()
