"""Integration tests for api/domains/stories/crud/texts.py: an update's generated
text on `story_updates`. Real Postgres."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from api.domains.stories.crud.texts import (
    mark_story_text_failed,
    select_entry_contents,
    select_story_texts,
    upsert_story_text,
)
from infrastructure.models.news import NewsEntryModel
from tests.integration.api.story_helpers import StoryWorld

NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)


async def _updates(db):
    """A standalone article's update (no headline) and a shared one
    (with a grouping headline)."""
    world = StoryWorld(db)
    tag = await world.tag("Story Text Tag")
    standalone = await world.entry(tag)
    shared = await world.group(
        "Grouping headline", tag, [await world.entry(tag), await world.entry(tag)]
    )
    return standalone, shared


async def _text(db, update_id):
    db.expire_all()
    return (await select_story_texts([update_id], db))[update_id]


async def test_select_story_texts_is_empty_for_unknown_ids(db_session):
    assert await select_story_texts(["missing"], db_session) == {}
    assert await select_story_texts([], db_session) == {}
    assert await select_entry_contents([], db_session) == {}


async def test_an_update_starts_without_a_summary(db_session):
    standalone, shared = await _updates(db_session)

    texts = await select_story_texts([standalone, shared], db_session)

    assert texts[standalone].headline is None
    assert texts[shared].headline == "Grouping headline"
    assert all(t.summary is None and t.failed_at is None for t in texts.values())


async def test_upsert_fills_a_missing_headline_and_clears_the_failure(db_session):
    standalone, _ = await _updates(db_session)
    await mark_story_text_failed(standalone, NOW, db_session)
    later = NOW + timedelta(hours=2)

    await upsert_story_text(standalone, "Written headline", "New.", later, db_session)

    text = await _text(db_session, standalone)
    assert (text.headline, text.summary) == ("Written headline", "New.")
    assert text.generated_at == later
    assert text.failed_at is None


async def test_upsert_keeps_an_existing_headline_unless_told_to_replace_it(
    db_session,
):
    _, shared = await _updates(db_session)

    await upsert_story_text(shared, "Ignored", "Summary.", NOW, db_session)
    kept = await _text(db_session, shared)
    await upsert_story_text(
        shared, "Replaced", "Summary.", NOW, db_session, replace_headline=True
    )
    replaced = await _text(db_session, shared)

    assert (kept.headline, kept.summary) == ("Grouping headline", "Summary.")
    assert replaced.headline == "Replaced"


async def test_a_failure_after_success_keeps_the_text(db_session):
    standalone, _ = await _updates(db_session)
    await upsert_story_text(standalone, "Kept", "Kept summary.", NOW, db_session)
    failed_at = NOW + timedelta(hours=1)

    await mark_story_text_failed(standalone, failed_at, db_session)

    text = await _text(db_session, standalone)
    assert (text.headline, text.summary) == ("Kept", "Kept summary.")
    assert text.failed_at == failed_at


async def test_select_entry_contents_skips_missing_and_blank_content(db_session):
    world = StoryWorld(db_session)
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
