"""Integration tests for api/domains/stories/service/chat_context.py. Real
Postgres, no mocks."""

from api.domains.news.crud.entries import set_news_entry_content
from api.domains.stories.crud.grouping import set_news_entry_embedding
from api.domains.stories.crud.updates import merge_stories, update_story_title
from api.domains.stories.service.chat_context import (
    get_story_article_text,
    get_story_chat_context,
)
from tests.integration.api.story_helpers import StoryWorld


async def _story(world: StoryWorld):
    """A two-update story: a resignation (two articles, one with text and an
    embedding), then reactions (one paywalled article)."""
    tag = await world.tag("Chat Context Politics")
    resigns_a = await world.entry(
        tag, source="Source A", hours_old=30, title="Minister resigns"
    )
    resigns_b = await world.entry(
        tag, source="Source B", hours_old=28, title="Minister quits over scandal"
    )
    reacts = await world.entry(
        tag,
        source="Paywalled C",
        hours_old=2,
        title="Opposition reacts",
        paywalled=True,
    )
    first = await world.group("Minister resigns", tag, [resigns_a, resigns_b])
    second = await world.group("Opposition reacts", tag, [reacts])
    await merge_stories(first, [second], world.db)
    await update_story_title(first, "Huang scandal", world.db)
    await set_news_entry_content(
        resigns_a, "The minister resigned on Monday.", world.db
    )
    await set_news_entry_embedding(resigns_a, [0.1, 0.2, 0.3], world.db)
    athens = await world.region("Greece")
    await world.link_region(resigns_a, athens)
    await world.link_region(reacts, athens)
    return first, second, (resigns_a, resigns_b, reacts)


async def test_chat_context_holds_the_story_its_updates_and_articles(db_session):
    world = StoryWorld(db_session)
    story_id, second, (resigns_a, resigns_b, reacts) = await _story(world)

    context = await get_story_chat_context(story_id, db_session)

    assert context.id == story_id
    assert context.title == "Huang scandal"
    assert context.topics == ["Chat Context Politics"]
    assert context.regions == ["Greece"]
    assert [u.id for u in context.updates] == [story_id, second]
    assert context.updates[0].headline == "Minister resigns"
    assert context.updates[0].article_ids == [resigns_b, resigns_a]
    assert context.updates[1].article_ids == [reacts]

    articles = {a.id: a for a in context.articles}
    assert list(articles) == [resigns_b, resigns_a, reacts]
    assert articles[resigns_a].publisher == "Source A"
    assert articles[resigns_a].has_text is True
    assert articles[resigns_a].embedding == [0.1, 0.2, 0.3]
    assert articles[resigns_b].has_text is False
    assert articles[resigns_b].embedding is None
    assert articles[reacts].is_paywalled is True
    assert articles[reacts].url.startswith("https://example.com/")


async def test_chat_context_title_falls_back_to_the_first_headline(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Chat Context Untitled")
    entry = await world.entry(tag, title="Floods hit the north")
    story_id = await world.group("Floods", tag, [entry])

    context = await get_story_chat_context(story_id, db_session)

    assert context.title == "Floods"
    assert context.tldr is None


async def test_chat_context_is_none_for_a_merged_or_missing_story(db_session):
    world = StoryWorld(db_session)
    _, merged_away, _ = await _story(world)

    assert await get_story_chat_context(merged_away, db_session) is None
    assert await get_story_chat_context("missing", db_session) is None


async def test_article_text_is_read_only_within_the_story(db_session):
    world = StoryWorld(db_session)
    story_id, _, (resigns_a, resigns_b, _) = await _story(world)
    other_tag = await world.tag("Chat Context Other")
    outsider = await world.entry(other_tag, title="Unrelated")
    await world.group("Unrelated", other_tag, [outsider])
    await set_news_entry_content(outsider, "Secret text.", db_session)

    assert (
        await get_story_article_text(story_id, resigns_a, db_session)
        == "The minister resigned on Monday."
    )
    assert await get_story_article_text(story_id, resigns_b, db_session) is None
    assert await get_story_article_text(story_id, outsider, db_session) is None
    assert await get_story_article_text(story_id, "missing", db_session) is None
