"""Integration tests for api/crud/story_texts.py. Real Postgres."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from api.crud.story_texts import (
    mark_story_text_failed,
    select_entry_contents,
    select_story_texts,
    upsert_story_text,
)
from infrastructure.models.news import NewsEntryModel
from tests.integration.api.briefing_helpers import BriefingWorld

NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)


async def test_select_story_texts_is_empty_for_unknown_ids(db_session):
    assert await select_story_texts(["missing"], db_session) == {}
    assert await select_story_texts([], db_session) == {}
    assert await select_entry_contents([], db_session) == {}


async def test_upsert_inserts_then_replaces_and_clears_the_failure(db_session):
    await mark_story_text_failed("story-1", NOW, db_session)
    await upsert_story_text("story-1", "Old headline", "Old.", 2, NOW, db_session)
    later = NOW + timedelta(hours=2)
    await upsert_story_text("story-1", "New headline", "New.", 5, later, db_session)

    text = (await select_story_texts(["story-1"], db_session))["story-1"]

    assert text.headline == "New headline"
    assert text.summary == "New."
    assert text.publisher_count == 5
    assert text.generated_at == later
    assert text.failed_at is None


async def test_a_first_failure_creates_a_row_without_text(db_session):
    await mark_story_text_failed("story-2", NOW, db_session)

    text = (await select_story_texts(["story-2"], db_session))["story-2"]

    assert text.headline is None
    assert text.summary is None
    assert text.publisher_count is None
    assert text.failed_at == NOW


async def test_a_failure_after_success_keeps_the_text(db_session):
    await upsert_story_text("story-3", "Kept", "Kept summary.", 2, NOW, db_session)
    failed_at = NOW + timedelta(hours=1)
    await mark_story_text_failed("story-3", failed_at, db_session)

    text = (await select_story_texts(["story-3"], db_session))["story-3"]

    assert text.headline == "Kept"
    assert text.publisher_count == 2
    assert text.failed_at == failed_at


async def test_select_entry_contents_skips_missing_and_blank_content(db_session):
    world = BriefingWorld(db_session)
    tag = await world.tag("Story Text Tag")
    with_content = await world.entry(tag)
    blank = await world.entry(tag)
    without = await world.entry(tag)
    await db_session.execute(
        update(NewsEntryModel)
        .where(NewsEntryModel.id == with_content)
        .values(content="Body text.")
    )
    await db_session.execute(
        update(NewsEntryModel).where(NewsEntryModel.id == blank).values(content="  ")
    )
    await db_session.commit()

    contents = await select_entry_contents([with_content, blank, without], db_session)

    assert contents == {with_content: "Body text."}
