"""Unit tests for api/domains/newsletters/service/summaries.py. Pure-logic pieces
(candidate ranking/dedup) are tested directly with
no mocking; anything that touches the database or the LLM is tested with
those dependencies mocked, matching tests/unit/api/domains/news/service/test_tagging.py.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from api.domains.news.types import NewsEntryItem, NewsFeedItem
from api.domains.newsletters.service.summaries import (
    _MAX_SUMMARY_TOPICS,
    _MODEL_NAME,
    SummaryGenerationResult,
    TopicSummary,
    _rank_and_dedupe_candidates,
    generate_summary_content,
)
from api.domains.newsletters.types import SummaryCandidateItem
from api.domains.taxonomy.types import TagItem
from infrastructure.models.news import FeedType

_NOW = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)


def make_candidate(
    key: str, tag_id: str, source_count: int, hours_ago: float
) -> SummaryCandidateItem:
    return SummaryCandidateItem(
        item_key=key,
        tag_id=tag_id,
        source_count=source_count,
        most_recent_date=_NOW - timedelta(hours=hours_ago),
        entry_ids=[f"{key}-entry"],
    )


def test_rank_and_dedupe_orders_by_source_count_descending():
    candidates = [
        make_candidate("low", "tag-1", source_count=1, hours_ago=1),
        make_candidate("high", "tag-2", source_count=5, hours_ago=1),
    ]

    ranked = _rank_and_dedupe_candidates(candidates)

    assert [c.item_key for c in ranked] == ["high", "low"]


def test_rank_and_dedupe_breaks_source_count_ties_by_recency():
    candidates = [
        make_candidate("older", "tag-1", source_count=2, hours_ago=5),
        make_candidate("newer", "tag-2", source_count=2, hours_ago=1),
    ]

    ranked = _rank_and_dedupe_candidates(candidates)

    assert [c.item_key for c in ranked] == ["newer", "older"]


def test_rank_and_dedupe_keeps_only_the_top_candidate_per_tag():
    candidates = [
        make_candidate("f1-big", "motorsport", source_count=4, hours_ago=1),
        make_candidate("f1-small", "motorsport", source_count=1, hours_ago=1),
    ]

    ranked = _rank_and_dedupe_candidates(candidates)

    assert [c.item_key for c in ranked] == ["f1-big"]


def test_rank_and_dedupe_caps_at_max_summary_topics():
    candidates = [
        make_candidate(f"tag-{i}", f"tag-{i}", source_count=1, hours_ago=1)
        for i in range(_MAX_SUMMARY_TOPICS + 2)
    ]

    ranked = _rank_and_dedupe_candidates(candidates)

    assert len(ranked) == _MAX_SUMMARY_TOPICS


def make_news_entry(id_: str, title: str) -> NewsEntryItem:
    return NewsEntryItem(
        id=id_,
        title=title,
        url=f"https://example.com/{id_}",
        date=_NOW,
        external_id=f"ext-{id_}",
        news_feed=NewsFeedItem(
            id="source-1",
            name="Reuters",
            feed_url="https://example.com/reuters.xml",
            feed_type=FeedType.RSS,
        ),
    )


def patch_generation_dependencies(*, entries_by_id, tags_by_id, generation_result):
    async def fake_select_entries(entry_ids, _db):
        return [entries_by_id[entry_id] for entry_id in entry_ids]

    async def fake_select_tag(tag_id, _db):
        return tags_by_id.get(tag_id)

    return (
        patch(
            "api.domains.newsletters.service.summaries.get_news_entries",
            AsyncMock(side_effect=fake_select_entries),
        ),
        patch(
            "api.domains.newsletters.service.summaries.find_tag",
            AsyncMock(side_effect=fake_select_tag),
        ),
        patch(
            "api.domains.newsletters.service.summaries.generate_topic_paragraphs",
            AsyncMock(return_value=generation_result),
        ),
        patch(
            "api.domains.newsletters.service.summaries.insert_summary_topics",
            AsyncMock(),
        ),
        patch(
            "api.domains.newsletters.service.summaries.set_summary_completed",
            AsyncMock(),
        ),
        patch(
            "api.domains.newsletters.service.summaries.set_summary_failed", AsyncMock()
        ),
    )


async def test_generate_summary_content_persists_a_paragraph_per_topic():
    entry = make_news_entry("e1", "Norris takes pole")
    generation_result = SummaryGenerationResult(
        topics=[TopicSummary(index=0, text="Norris took pole at Zandvoort.")]
    )
    (
        p_entries,
        p_tag,
        p_generate,
        p_insert,
        p_completed,
        p_failed,
    ) = patch_generation_dependencies(
        entries_by_id={"e1": entry},
        tags_by_id={
            "tag-1": TagItem(id="tag-1", title="Formula 1", category_id="cat-1")
        },
        generation_result=generation_result,
    )
    with (
        p_entries,
        p_tag,
        p_generate,
        p_insert as mock_insert,
        p_completed as mock_completed,
        p_failed,
    ):
        await generate_summary_content(
            "summary-1", [{"tag_id": "tag-1", "entry_ids": ["e1"]}], "db-session"
        )

    mock_insert.assert_awaited_once_with(
        "summary-1",
        [
            {
                "position": 0,
                "tag_id": "tag-1",
                "text": "Norris took pole at Zandvoort.",
                "entry_ids": ["e1"],
            }
        ],
        "db-session",
    )
    mock_completed.assert_awaited_once_with("summary-1", _MODEL_NAME, "db-session")


async def test_generate_summary_content_completes_with_no_topics_when_empty():
    (
        p_entries,
        p_tag,
        p_generate,
        p_insert,
        p_completed,
        p_failed,
    ) = patch_generation_dependencies(
        entries_by_id={},
        tags_by_id={},
        generation_result=SummaryGenerationResult(topics=[]),
    )
    with (
        p_entries,
        p_tag,
        p_generate as mock_generate,
        p_insert as mock_insert,
        p_completed as mock_completed,
        p_failed,
    ):
        await generate_summary_content("summary-1", [], "db-session")

    mock_generate.assert_not_awaited()
    mock_insert.assert_not_awaited()
    mock_completed.assert_awaited_once_with("summary-1", _MODEL_NAME, "db-session")


async def test_generate_summary_content_skips_a_topic_whose_entries_are_gone():
    (
        p_entries,
        p_tag,
        p_generate,
        p_insert,
        p_completed,
        p_failed,
    ) = patch_generation_dependencies(
        entries_by_id={},
        tags_by_id={},
        generation_result=SummaryGenerationResult(topics=[]),
    )
    with (
        p_entries,
        p_tag,
        p_generate as mock_generate,
        p_insert,
        p_completed as mock_completed,
        p_failed,
    ):
        await generate_summary_content(
            "summary-1", [{"tag_id": "tag-1", "entry_ids": []}], "db-session"
        )

    mock_generate.assert_not_awaited()
    mock_completed.assert_awaited_once_with("summary-1", _MODEL_NAME, "db-session")


async def test_generate_summary_content_marks_failed_on_llm_error():
    entry = make_news_entry("e1", "Norris takes pole")
    (
        p_entries,
        p_tag,
        p_generate,
        p_insert,
        p_completed,
        p_failed,
    ) = patch_generation_dependencies(
        entries_by_id={"e1": entry},
        tags_by_id={
            "tag-1": TagItem(id="tag-1", title="Formula 1", category_id="cat-1")
        },
        generation_result=SummaryGenerationResult(topics=[]),
    )
    p_generate_raises = patch(
        "api.domains.newsletters.service.summaries.generate_topic_paragraphs",
        AsyncMock(side_effect=RuntimeError("Anthropic API timed out")),
    )
    with (
        p_entries,
        p_tag,
        p_generate_raises,
        p_insert as mock_insert,
        p_completed as mock_completed,
        p_failed as mock_failed,
    ):
        await generate_summary_content(
            "summary-1", [{"tag_id": "tag-1", "entry_ids": ["e1"]}], "db-session"
        )

    mock_insert.assert_not_awaited()
    mock_completed.assert_not_awaited()
    mock_failed.assert_awaited_once_with(
        "summary-1", "Anthropic API timed out", "db-session"
    )
