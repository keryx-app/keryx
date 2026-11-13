"""Integration tests for api/services/story_texts.py. Real Postgres; the
LLM call (`generate_story_text`) is mocked."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from api.crud.story_texts import select_story_texts
from api.services.story_texts import GeneratedStoryText, write_story_texts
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
    assert (text.headline, text.publisher_count) == ("Floods hit the north", 2)

    # Force a rewrite (as if publishers had doubled) that fails: the old text
    # must stay and the failure must be recorded.
    later = now + timedelta(hours=2)
    with (
        patch(
            "api.services.story_texts.generate_story_text",
            AsyncMock(side_effect=RuntimeError("LLM down")),
        ),
        patch("api.services.story_texts.needs_story_text", return_value=True),
    ):
        assert await write_story_texts([group], db_session, later) == []

    text = (await select_story_texts([group], db_session))[group]
    assert text.headline == "Floods hit the north"
    assert text.failed_at == later
