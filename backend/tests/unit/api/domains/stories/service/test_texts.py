"""Unit tests for the generation part of api/domains/stories/service/texts.py. The
LLM call (`generate_story_text`) and every CRUD function are mocked."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from api.domains.stories.service.events import story_events, top_stories_events
from api.domains.stories.service.texts import (
    GeneratedStoryText,
    build_story_prompt,
    notify_story_texts_ready,
    record_story_text,
    write_story_texts,
)
from api.domains.stories.types import StoryArticleRow, StoryTextRow
from api.platform.pubsub import EventChannel

NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)


def article(
    entry_id: str,
    item_id: str = "story-1",
    source: str = "BBC",
    hours_old: float = 1,
) -> StoryArticleRow:
    return StoryArticleRow(
        entry_id=entry_id,
        item_id=item_id,
        title=f"Title {entry_id}",
        url=f"https://example.com/{entry_id}",
        date=NOW - timedelta(hours=hours_old),
        source_id=f"src-{source}",
        source_name=source,
        is_paywalled=False,
        headline="Group title",
        tag_id="politics",
        tag_title="Politics",
    )


def existing(
    item_id: str = "story-1",
    summary: str | None = None,
    failed_minutes_ago: float | None = None,
) -> StoryTextRow:
    """The text columns of an existing update: no summary by default."""
    return StoryTextRow(
        item_id=item_id,
        headline=None,
        summary=summary,
        generated_at=NOW - timedelta(hours=5) if summary else None,
        failed_at=(
            NOW - timedelta(minutes=failed_minutes_ago)
            if failed_minutes_ago is not None
            else None
        ),
    )


GENERATED = GeneratedStoryText(headline="New headline", summary="New summary.")


def patches(articles, texts=None, contents=None, generate=None):
    if texts is None:
        texts = {
            item_id: existing(item_id) for item_id in {a.item_id for a in articles}
        }
    return {
        "select_story_texts": AsyncMock(return_value=texts),
        "select_story_articles": AsyncMock(return_value=articles),
        "select_entry_contents": AsyncMock(return_value=contents or {}),
        "generate_story_text": generate or AsyncMock(return_value=GENERATED),
        "upsert_story_text": AsyncMock(),
        "mark_story_text_failed": AsyncMock(),
    }


async def run(item_ids, mocks):
    from contextlib import ExitStack

    with ExitStack() as stack:
        for name, mock in mocks.items():
            stack.enter_context(
                patch(f"api.domains.stories.service.texts.{name}", mock)
            )
        return await write_story_texts(item_ids, "db", NOW)


def test_a_headline_over_twelve_words_is_rejected():
    with pytest.raises(ValidationError):
        GeneratedStoryText(headline=" ".join(["word"] * 13), summary="Fine.")


@pytest.mark.parametrize("headline", ["", "   "])
def test_an_empty_headline_is_rejected(headline):
    with pytest.raises(ValidationError):
        GeneratedStoryText(headline=headline, summary="Fine.")


@pytest.mark.parametrize("summary", ["", "   "])
def test_an_empty_summary_is_rejected(summary):
    with pytest.raises(ValidationError):
        GeneratedStoryText(headline="Fine", summary=summary)


def test_a_summary_is_trimmed():
    assert GeneratedStoryText(headline="Fine", summary="  Ok.  ").summary == "Ok."


def test_a_twelve_word_headline_is_kept_and_trimmed():
    headline = " ".join(["word"] * 12)
    assert GeneratedStoryText(headline=f" {headline} ", summary="Ok.").headline == (
        headline
    )


def test_the_prompt_lists_titles_with_publishers_and_truncated_content():
    articles = [article("e1", source="BBC"), article("e2", source="Reuters")]
    prompt = build_story_prompt(articles, {"e1": "x" * 2000})

    assert "- BBC: Title e1" in prompt
    assert "- Reuters: Title e2" in prompt
    assert "x" * 1500 in prompt
    assert "x" * 1501 not in prompt


def test_the_prompt_is_capped_at_eight_articles():
    articles = [article(f"e{i}") for i in range(10)]
    prompt = build_story_prompt(articles, {})

    assert "Title e7" in prompt
    assert "Title e8" not in prompt


async def test_an_update_without_a_summary_gets_one():
    mocks = patches([article("e1", source="BBC"), article("e2", source="AP")])

    ready = await run(["story-1"], mocks)

    assert ready == ["story-1"]
    mocks["upsert_story_text"].assert_awaited_once_with(
        "story-1", "New headline", "New summary.", NOW, "db"
    )


async def test_only_the_updates_own_articles_go_into_its_prompt():
    mocks = patches(
        [article("e1"), article("e2", item_id="story-2", source="AP")],
        texts={"story-1": existing("story-1")},
    )

    await run(["story-1"], mocks)

    mocks["select_story_articles"].assert_awaited_once_with(["story-1"], "db")
    prompt = mocks["generate_story_text"].await_args.args[0]
    assert "Title e1" in prompt and "Title e2" not in prompt


async def test_an_update_with_a_summary_is_never_rewritten():
    mocks = patches(
        [article("e1", source="A"), article("e2", source="B")],
        texts={"story-1": existing(summary="Old.")},
    )

    assert await run(["story-1"], mocks) == []
    mocks["generate_story_text"].assert_not_awaited()


async def test_an_id_that_is_no_longer_an_update_is_skipped():
    mocks = patches([article("e1")], texts={})

    assert await run(["story-1"], mocks) == []
    mocks["generate_story_text"].assert_not_awaited()


async def test_a_story_that_failed_recently_is_skipped():
    mocks = patches(
        [article("e1")],
        texts={"story-1": existing(failed_minutes_ago=30)},
    )

    assert await run(["story-1"], mocks) == []
    mocks["generate_story_text"].assert_not_awaited()


async def test_a_story_with_no_articles_is_skipped_without_a_failure():
    mocks = patches([])

    assert await run(["story-1"], mocks) == []
    mocks["mark_story_text_failed"].assert_not_awaited()


async def test_a_failed_generation_is_recorded_and_the_others_still_run():
    async def generate(prompt):
        if "Title e1" in prompt:
            raise RuntimeError("LLM down")
        return GENERATED

    mocks = patches(
        [article("e1"), article("e2", item_id="story-2")],
        generate=AsyncMock(side_effect=generate),
    )

    ready = await run(["story-1", "story-2"], mocks)

    assert ready == ["story-2"]
    mocks["mark_story_text_failed"].assert_awaited_once_with("story-1", NOW, "db")
    mocks["upsert_story_text"].assert_awaited_once()


from api.domains.stories.service.texts import story_texts_event  # noqa: E402


def test_the_event_key_is_stable_for_the_same_ids_in_the_same_hour():
    first = story_texts_event(["b", "a", "a"], NOW)
    second = story_texts_event(["a", "b"], NOW + timedelta(minutes=30))

    assert first.name == "stories/texts.requested"
    assert first.data["item_ids"] == ["a", "b"]
    assert first.data["key"] == second.data["key"]


def test_the_event_key_changes_with_the_hour_and_the_ids():
    key = story_texts_event(["a"], NOW).data["key"]

    assert story_texts_event(["a"], NOW + timedelta(hours=1)).data["key"] != key
    assert story_texts_event(["a", "b"], NOW).data["key"] != key


def _notify_patches(stories):
    return (
        patch(
            "api.domains.stories.service.texts.select_story_ids_of_updates",
            AsyncMock(return_value=stories),
        ),
        patch.object(EventChannel, "publish", autospec=True),
    )


async def test_notify_publishes_the_updated_ids_to_top_stories():
    p = _notify_patches({})
    with p[0], p[1] as publish:
        await notify_story_texts_ready(["a", "b"], "db")

    publish.assert_awaited_once_with(
        top_stories_events, "top_stories.updated", {"update_ids": ["a", "b"]}
    )


async def test_notify_publishes_each_story_its_updated_updates():
    p = _notify_patches({"story-1": ["a", "b"], "story-2": ["c"]})
    with p[0], p[1] as publish:
        await notify_story_texts_ready(["a", "b", "c"], "db")

    assert [call.args for call in publish.await_args_list[1:]] == [
        (story_events("story-1"), "story.updated", {"update_ids": ["a", "b"]}),
        (story_events("story-2"), "story.updated", {"update_ids": ["c"]}),
    ]


async def test_notify_publishes_no_story_event_for_updates_in_no_story():
    p = _notify_patches({})
    with p[0], p[1] as publish:
        await notify_story_texts_ready(["a"], "db")

    # Only the Top stories event goes out.
    assert [call.args[0] for call in publish.await_args_list] == [top_stories_events]


async def test_record_story_text_stores_the_text_then_notifies_readers():
    calls = []

    async def upsert(*args, **kwargs):
        assert kwargs == {"replace_headline": True}
        calls.append(("upsert", args))

    async def notify(*args):
        calls.append(("notify", args))

    with (
        patch("api.domains.stories.service.texts.upsert_story_text", upsert),
        patch("api.domains.stories.service.texts.notify_story_texts_ready", notify),
    ):
        await record_story_text("story-1", "Headline", "Summary.", "db", NOW)

    assert calls == [
        ("upsert", ("story-1", "Headline", "Summary.", NOW, "db")),
        ("notify", (["story-1"], "db")),
    ]
