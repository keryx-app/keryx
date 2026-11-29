"""Integration tests for story-text requesting
(api/domains/ranking/service/story_texts.py) against a real Postgres.
"""

from datetime import UTC, datetime

from api.domains.ranking.service.story_texts import request_story_texts
from api.domains.ranking.service.top_stories import compute_top_story_candidates
from api.domains.stories.crud.texts import upsert_story_text
from tests.integration.api.story_helpers import StoryWorld


async def test_request_asks_for_the_updates_top_stories_show(
    db_session, test_user, story_texts_inngest_client
):
    world = StoryWorld(db_session)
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
    assert event.name == "stories/texts.requested"
    assert event.data["item_ids"] == [fresh]
    assert old not in event.data["item_ids"]
