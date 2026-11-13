"""Data access for generated story text (`story_texts`, KER-185) and the
article bodies the prompt is built from. `api.services.story_text_rules` owns
the rules."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.briefing import StoryText
from infrastructure.models.news import NewsEntryModel


class StoryTextRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    item_id: str
    headline: str | None
    summary: str | None
    publisher_count: int | None
    generated_at: datetime | None
    failed_at: datetime | None


async def select_story_texts(
    item_ids: list[str], db: AsyncSession
) -> dict[str, StoryTextRow]:
    if not item_ids:
        return {}
    result = await db.execute(
        select(StoryText)
        .where(StoryText.item_id.in_(item_ids))
        .execution_options(populate_existing=True)
    )
    return {row.item_id: StoryTextRow.model_validate(row) for row in result.scalars()}


async def upsert_story_text(
    item_id: str,
    headline: str,
    summary: str,
    publisher_count: int,
    now: datetime,
    db: AsyncSession,
) -> None:
    """Stores freshly generated text and clears any earlier failure, then
    commits."""
    values = {
        "headline": headline,
        "summary": summary,
        "publisher_count": publisher_count,
        "generated_at": now,
        "failed_at": None,
    }
    await db.execute(
        pg_insert(StoryText)
        .values(item_id=item_id, **values)
        .on_conflict_do_update(index_elements=[StoryText.item_id], set_=values)
    )
    await db.commit()


async def mark_story_text_failed(item_id: str, now: datetime, db: AsyncSession) -> None:
    """Records a failed attempt and commits. Existing text is kept."""
    await db.execute(
        pg_insert(StoryText)
        .values(item_id=item_id, failed_at=now)
        .on_conflict_do_update(
            index_elements=[StoryText.item_id], set_={"failed_at": now}
        )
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
