"""Data access for a story update's generated text (KER-185, KER-224) and the
article bodies the prompt is built from. The text lives on `story_updates`:
its `headline`, `summary` and the summary's bookkeeping.
`api.services.story_text_rules` owns the rules."""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import NewsEntryModel, StoryUpdate


class StoryTextRow(BaseModel):
    item_id: str
    headline: str | None
    summary: str | None
    generated_at: datetime | None
    failed_at: datetime | None


async def select_story_texts(
    item_ids: list[str], db: AsyncSession
) -> dict[str, StoryTextRow]:
    """The text of each update in `item_ids`. Ids that aren't updates are
    left out."""
    if not item_ids:
        return {}
    result = await db.execute(
        select(
            StoryUpdate.id,
            StoryUpdate.headline,
            StoryUpdate.summary,
            StoryUpdate.summary_generated_at,
            StoryUpdate.summary_failed_at,
        ).where(StoryUpdate.id.in_(item_ids))
    )
    return {
        update_id: StoryTextRow(
            item_id=update_id,
            headline=headline,
            summary=summary,
            generated_at=generated_at,
            failed_at=failed_at,
        )
        for update_id, headline, summary, generated_at, failed_at in result.all()
    }


async def upsert_story_text(
    item_id: str,
    headline: str,
    summary: str,
    now: datetime,
    db: AsyncSession,
    replace_headline: bool = False,
) -> None:
    """Stores a freshly written summary and clears any earlier failure, then
    commits. `headline` is only used when the update has none, unless
    `replace_headline`."""
    new_headline = (
        headline if replace_headline else func.coalesce(StoryUpdate.headline, headline)
    )
    await db.execute(
        update(StoryUpdate)
        .where(StoryUpdate.id == item_id)
        .values(
            headline=new_headline,
            summary=summary,
            summary_generated_at=now,
            summary_failed_at=None,
        )
    )
    await db.commit()


async def mark_story_text_failed(item_id: str, now: datetime, db: AsyncSession) -> None:
    """Records a failed attempt and commits. Existing text is kept."""
    await db.execute(
        update(StoryUpdate)
        .where(StoryUpdate.id == item_id)
        .values(summary_failed_at=now)
    )
    await db.commit()


async def select_entry_contents(
    entry_ids: list[str], db: AsyncSession
) -> dict[str, str]:
    """Extracted article text by entry id. Entries with no or blank text are
    left out."""
    if not entry_ids:
        return {}
    result = await db.execute(
        select(NewsEntryModel.id, NewsEntryModel.content).where(
            NewsEntryModel.id.in_(entry_ids), NewsEntryModel.content.is_not(None)
        )
    )
    return {entry_id: content for entry_id, content in result.all() if content.strip()}
