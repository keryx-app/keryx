"""Unit tests for the stories domain's SSE channels."""

from api.domains.stories.service.events import story_events, top_stories_events


def test_channel_names_match_what_the_frontend_subscribes_to():
    assert top_stories_events.name == "top-stories:events"
    assert story_events("story-1").name == "story:story-1:events"
