"""Data-access layer for the `user_entity_signals` table: learned, never-
shown entity weights per reader (KER-197). Written only by the daily
`learn-entity-signals` job; read by the scoring expression in
`api/domains/ranking/crud/scoring.py`."""

import uuid
from datetime import datetime

from sqlalchemy import delete, insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.user import UserEntitySignal


async def replace_user_entity_signals(
    user_id: uuid.UUID,
    weights: dict[str, float],
    computed_at: datetime,
    db: AsyncSession,
) -> None:
    """Replaces every signal row of the reader with `weights`, stamped
    `computed_at`, in one transaction. Empty `weights` clears the reader."""
    await db.execute(
        delete(UserEntitySignal).where(UserEntitySignal.user_id == user_id)
    )
    if weights:
        await db.execute(
            insert(UserEntitySignal),
            [
                {
                    "user_id": user_id,
                    "entity_id": entity_id,
                    "weight": weight,
                    "computed_at": computed_at,
                }
                for entity_id, weight in weights.items()
            ],
        )
    await db.commit()


async def delete_entity_signals_computed_before(
    cutoff: datetime, db: AsyncSession
) -> int:
    """Deletes every row with `computed_at` before `cutoff`. Returns how
    many it deleted."""
    result = await db.execute(
        delete(UserEntitySignal).where(UserEntitySignal.computed_at < cutoff)
    )
    await db.commit()
    return result.rowcount
