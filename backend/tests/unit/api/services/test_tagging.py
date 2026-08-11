"""Unit tests for the news-tagging service (api/services/tagging.py).

`classify_titles` -- the function that actually calls the LLM -- is mocked
throughout, since exercising it for real means calling the live Anthropic
API, which unit tests must never do.
"""

import logging
from unittest.mock import AsyncMock, patch

from api.crud.news import NewsEntryItem, NewsSourceItem
from api.crud.tags import TagCategoryItem, TagItem
from api.services.tagging import (
    _MAX_ENTRIES_PER_CLASSIFICATION_CALL,
    ArticleTag,
    ClassificationResult,
    classify_and_tag_news_entries,
)
from infrastructure.models.news import FeedType


def make_entry(id_: str, title: str) -> NewsEntryItem:
    return NewsEntryItem(
        id=id_,
        title=title,
        url="https://example.com/article",
        date="2026-01-01T00:00:00Z",
        external_id=f"ext-{id_}",
        news_source=NewsSourceItem(
            id="source-1",
            name="Reuters",
            feed_url="https://example.com/reuters.xml",
            feed_type=FeedType.RSS,
        ),
    )


def make_tag(id_: str, title: str, category_id: str) -> TagItem:
    return TagItem(id=id_, title=title, category_id=category_id)


def make_category(id_: str, name: str) -> TagCategoryItem:
    return TagCategoryItem(id=id_, name=name)


def patch_dependencies(*, tags, entries, categories, classification):
    return (
        patch("api.services.tagging.select_tags", AsyncMock(return_value=tags)),
        patch(
            "api.services.tagging.select_news_entries_by_ids",
            AsyncMock(return_value=entries),
        ),
        patch(
            "api.services.tagging.select_tag_categories",
            AsyncMock(return_value=categories),
        ),
        patch(
            "api.services.tagging.classify_titles",
            AsyncMock(return_value=classification),
        ),
        patch("api.services.tagging.set_news_entry_tag", AsyncMock()),
    )


async def test_classify_and_tag_news_entries_tags_confident_matches():
    entries = [make_entry("entry-1", "Local team wins championship")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[ArticleTag(index=0, tag="Football")]
    )

    (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag,
    ) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag as mock_set,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_awaited_once_with("entry-1", "tag-1", "db-session")


async def test_classify_and_tag_news_entries_leaves_unmatched_entries_untagged():
    entries = [make_entry("entry-1", "A story about nothing in particular")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(articles=[ArticleTag(index=0, tag=None)])

    (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag,
    ) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag as mock_set,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_not_awaited()


async def test_classify_and_tag_news_entries_skips_llm_call_when_no_tags_configured():
    with (
        patch("api.services.tagging.select_tags", AsyncMock(return_value=[])),
        patch(
            "api.services.tagging.select_news_entries_by_ids", AsyncMock()
        ) as mock_select_entries,
        patch("api.services.tagging.classify_titles", AsyncMock()) as mock_classify,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_select_entries.assert_not_awaited()
    mock_classify.assert_not_awaited()


async def test_classify_and_tag_news_entries_skips_unknown_tag_from_llm():
    entries = [make_entry("entry-1", "Local team wins championship")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[ArticleTag(index=0, tag="NotARealTag")]
    )

    (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag,
    ) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag as mock_set,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_not_awaited()


async def test_classify_and_tag_news_entries_skips_out_of_range_index():
    entries = [make_entry("entry-1", "Local team wins championship")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[ArticleTag(index=5, tag="Football")]
    )

    (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag,
    ) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag as mock_set,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_not_awaited()


async def test_classify_and_tag_news_entries_logs_per_category_totals(caplog):
    """Only summary totals are logged -- per-category tagged counts plus how
    many entries were left untagged -- never the prompt or the raw LLM
    response, which could contain the full text of every article title."""
    entries = [
        make_entry("entry-1", "Local team wins championship"),
        make_entry("entry-2", "Election results announced"),
        make_entry("entry-3", "A story about nothing in particular"),
    ]
    tags = [
        make_tag("tag-1", "Football", "cat-sports"),
        make_tag("tag-2", "Elections", "cat-politics"),
    ]
    categories = [
        make_category("cat-sports", "Sports"),
        make_category("cat-politics", "Politics"),
    ]
    classification = ClassificationResult(
        articles=[
            ArticleTag(index=0, tag="Football"),
            ArticleTag(index=1, tag="Elections"),
            ArticleTag(index=2, tag=None),
        ]
    )

    (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag,
    ) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag,
        caplog.at_level(logging.INFO, logger="api.services.tagging"),
    ):
        await classify_and_tag_news_entries(
            ["entry-1", "entry-2", "entry-3"], "db-session"
        )

    [summary] = [
        message
        for record in caplog.records
        if (message := record.getMessage()).startswith("Classified")
    ]
    assert "3 entries" in summary
    assert "Sports: 1" in summary
    assert "Politics: 1" in summary
    assert "untagged: 1" in summary


async def test_classify_and_tag_news_entries_splits_large_batches_into_chunks():
    """A batch larger than the per-call cap must be split into multiple
    `classify_titles` calls, each no larger than the cap. An unbounded
    single call risks the LLM's JSON response exceeding its max_tokens
    budget, which truncates the tool call and fails structured-output
    validation for the *entire* batch -- this is the bug this test guards
    against."""
    entry_count = _MAX_ENTRIES_PER_CLASSIFICATION_CALL + 1
    entries = [make_entry(f"entry-{i}", f"Title {i}") for i in range(entry_count)]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]

    async def classify_titles_side_effect(chunk_entries, _tags, _category_name_by_id):
        return ClassificationResult(
            articles=[
                ArticleTag(index=i, tag="Football") for i in range(len(chunk_entries))
            ]
        )

    entry_ids = [entry.id for entry in entries]
    with (
        patch("api.services.tagging.select_tags", AsyncMock(return_value=tags)),
        patch(
            "api.services.tagging.select_news_entries_by_ids",
            AsyncMock(return_value=entries),
        ),
        patch(
            "api.services.tagging.select_tag_categories",
            AsyncMock(return_value=categories),
        ),
        patch(
            "api.services.tagging.classify_titles",
            AsyncMock(side_effect=classify_titles_side_effect),
        ) as mock_classify,
        patch("api.services.tagging.set_news_entry_tag", AsyncMock()) as mock_set,
    ):
        await classify_and_tag_news_entries(entry_ids, "db-session")

    assert mock_classify.await_count == 2
    call_sizes = [len(call.args[0]) for call in mock_classify.await_args_list]
    assert call_sizes == [_MAX_ENTRIES_PER_CLASSIFICATION_CALL, 1]

    tagged_entry_ids = {call.args[0] for call in mock_set.await_args_list}
    assert tagged_entry_ids == set(entry_ids)


async def test_classify_and_tag_news_entries_continues_after_a_chunk_fails():
    """One chunk's `classify_titles` call failing (e.g. the LLM's response
    was truncated and failed structured-output validation) must not stop
    other chunks from being classified -- otherwise a single oversized or
    unlucky batch could leave every other, unrelated entry untagged too."""
    entry_count = _MAX_ENTRIES_PER_CLASSIFICATION_CALL + 1
    entries = [make_entry(f"entry-{i}", f"Title {i}") for i in range(entry_count)]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]

    call_count = 0

    async def classify_titles_side_effect(chunk_entries, _tags, _category_name_by_id):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise ValueError("simulated validation failure")
        return ClassificationResult(
            articles=[
                ArticleTag(index=i, tag="Football") for i in range(len(chunk_entries))
            ]
        )

    entry_ids = [entry.id for entry in entries]
    with (
        patch("api.services.tagging.select_tags", AsyncMock(return_value=tags)),
        patch(
            "api.services.tagging.select_news_entries_by_ids",
            AsyncMock(return_value=entries),
        ),
        patch(
            "api.services.tagging.select_tag_categories",
            AsyncMock(return_value=categories),
        ),
        patch(
            "api.services.tagging.classify_titles",
            AsyncMock(side_effect=classify_titles_side_effect),
        ),
        patch("api.services.tagging.set_news_entry_tag", AsyncMock()) as mock_set,
    ):
        await classify_and_tag_news_entries(entry_ids, "db-session")

    # Only the second chunk's single entry got tagged -- the first,
    # cap-sized chunk was left untagged rather than crashing the whole run.
    assert mock_set.await_count == 1
