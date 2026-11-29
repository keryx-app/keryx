"""Integration tests for api/services/story_texts.py. Real Postgres; the
LLM call (`generate_story_text`) is mocked."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from api.crud.story_texts import select_story_texts, upsert_story_text
from api.services.story_texts import (
    GeneratedStoryText,
    request_story_texts,
    write_story_texts,
)
from api.services.top_stories import compute_top_story_candidates
from tests.integration.api.briefing_helpers import BriefingWorld, candidate_row


async def test_writes_text_then_keeps_it_after_a_later_failure(db_session):
    world = BriefingWorld(db_session)
    tag = await world.tag("Story Text Service Tag")
    a = await world.entry(tag, source="Source A", title="Floods hit the north")
    b = await world.entry(tag, source="Source B", title="Rivers burst banks")
    group = await world.group("Floods", tag, [a, b])
    await world.candidates([candidate_row(group, tag, publishers=2)])
    now = datetime.now(UTC)

    generated = GeneratedStoryText(headline="Floods hit the north", summary="Rain.")
    with patch(
        "api.services.story_texts.generate_story_text",
        AsyncMock(return_value=generated),
    ) as generate:
        assert await write_story_texts([group], db_session, now) == [group]
    prompt = generate.await_args.args[0]
    assert "Source A: Floods hit the north" in prompt
    assert "Source B: Rivers burst banks" in prompt

    text = (await select_story_texts([group], db_session))[group]
    # The update's grouping headline is kept; only the summary is new.
    assert (text.headline, text.summary) == ("Floods", "Rain.")

    # Force a rewrite that fails: the old text must stay and the failure
    # must be recorded.
    later = now + timedelta(hours=2)
    with (
        patch(
            "api.services.story_texts.generate_story_text",
            AsyncMock(side_effect=RuntimeError("LLM down")),
        ),
        patch("api.services.story_texts.needs_story_text", return_value=True),
    ):
        assert await write_story_texts([group], db_session, later) == []

    db_session.expire_all()
    text = (await select_story_texts([group], db_session))[group]
    assert (text.headline, text.summary) == ("Floods", "Rain.")
    assert text.failed_at == later


async def test_a_standalone_article_gets_both_a_headline_and_a_summary(db_session):
    world = BriefingWorld(db_session)
    tag = await world.tag("Story Text Standalone Tag")
    entry = await world.entry(tag, source="Source A", title="Floods hit the north")
    await world.candidates([candidate_row(entry, tag, publishers=1)])

    generated = GeneratedStoryText(headline="Northern floods", summary="Rain.")
    with patch(
        "api.services.story_texts.generate_story_text",
        AsyncMock(return_value=generated),
    ):
        assert await write_story_texts([entry], db_session) == [entry]

    db_session.expire_all()
    text = (await select_story_texts([entry], db_session))[entry]
    assert (text.headline, text.summary) == ("Northern floods", "Rain.")


async def test_request_asks_for_the_updates_top_stories_show(
    db_session, test_user, story_texts_inngest_client
):
    world = BriefingWorld(db_session)
    tag = await world.tag("Story Text Top Stories Tag")
    fresh = await world.group(
        "Fresh",
        tag,
        [
            await world.entry(tag, source="Source A", title="Fresh A"),
            await world.entry(tag, source="Source B", title="Fresh B"),
        ],
    )
    written = await world.entry(tag, source="Source A", title="Written")
    await upsert_story_text(written, "Written", "Done.", datetime.now(UTC), db_session)
    old = await world.entry(tag, source="Source A", title="Old", hours_old=40 * 24)
    await compute_top_story_candidates(datetime.now(UTC), db_session)

    await request_story_texts([test_user.id], db_session)

    # The written update needs no text, and the old one is in no period.
    [event] = story_texts_inngest_client.send.await_args.args
    assert event.name == "briefing/stories.selected"
    assert event.data["item_ids"] == [fresh]
    assert old not in event.data["item_ids"]
