"""Unit tests for the news-tagging service (api/domains/news/service/tagging/).

`classify_titles` -- the function that actually calls the LLM -- is mocked
throughout, since exercising it for real means calling the live Anthropic
API, which unit tests must never do.
"""

import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError

from api.domains.news.service.tagging.classifier import (
    _CONTENT_TRUNCATION_CHARS,
    _SYSTEM_PROMPT,
    MODEL_NAME,
    ArticleTag,
    ClassificationResult,
    RegionTag,
    _build_output_type,
    _build_prompt,
)
from api.domains.news.service.tagging.pipeline import (
    _MAX_ENTRIES_PER_CLASSIFICATION_CALL,
    _clean_entity_names,
    _clean_region_tags,
    classify_and_tag_news_entries,
)
from api.domains.news.types import NewsEntryItem, NewsFeedItem
from api.domains.taxonomy.types import RegionItem, TagCategoryItem, TagItem
from infrastructure.models.news import (
    ClassificationStatus,
    FeedType,
    RegionKind,
    RegionRole,
)


def make_entry(id_: str, title: str, content: str | None = None) -> NewsEntryItem:
    return NewsEntryItem(
        id=id_,
        title=title,
        url="https://example.com/article",
        date="2026-01-01T00:00:00Z",
        external_id=f"ext-{id_}",
        news_feed=NewsFeedItem(
            id="source-1",
            name="Reuters",
            feed_url="https://example.com/reuters.xml",
            feed_type=FeedType.RSS,
        ),
        content=content,
    )


def make_tag(id_: str, title: str, category_id: str) -> TagItem:
    return TagItem(id=id_, title=title, category_id=category_id)


def make_category(id_: str, name: str) -> TagCategoryItem:
    return TagCategoryItem(id=id_, name=name)


def patch_dependencies(*, tags, entries, categories, classification):
    return (
        patch(
            "api.domains.news.service.tagging.pipeline.list_tags",
            AsyncMock(return_value=tags),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.select_news_entries_by_ids",
            AsyncMock(return_value=entries),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.list_tag_categories",
            AsyncMock(return_value=categories),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.classify_titles",
            AsyncMock(return_value=classification),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.set_news_entry_tag", AsyncMock()
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.set_news_entries_classification_status",
            AsyncMock(),
        ),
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
        patch_set_status,
    ) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag as mock_set,
        patch_set_status as mock_status,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_awaited_once_with("entry-1", "tag-1", "db-session")
    # Last call wins: the chunk-wide default-to-FAILED sweep (see Step 3)
    # fires first, then this per-entry overwrite once the match is confirmed.
    mock_status.assert_awaited_with(
        ["entry-1"], ClassificationStatus.CLASSIFIED, MODEL_NAME, "db-session"
    )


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
        patch_set_status,
    ) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag as mock_set,
        patch_set_status as mock_status,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_not_awaited()
    mock_status.assert_awaited_with(
        ["entry-1"], ClassificationStatus.UNCATEGORIZED, MODEL_NAME, "db-session"
    )


async def test_classify_and_tag_news_entries_skips_llm_call_when_no_tags_configured():
    with (
        patch(
            "api.domains.news.service.tagging.pipeline.list_tags",
            AsyncMock(return_value=[]),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.select_news_entries_by_ids",
            AsyncMock(),
        ) as mock_select_entries,
        patch(
            "api.domains.news.service.tagging.pipeline.classify_titles", AsyncMock()
        ) as mock_classify,
        patch(
            "api.domains.news.service.tagging.pipeline.set_news_entries_classification_status",
            AsyncMock(),
        ) as mock_status,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_select_entries.assert_not_awaited()
    mock_classify.assert_not_awaited()
    # No tags configured means no attempt was made at all -- entries must be
    # left exactly as they were (PENDING), not touched.
    mock_status.assert_not_awaited()


async def test_classify_and_tag_news_entries_marks_unknown_tag_from_llm_as_failed():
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
        patch_set_status,
    ) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag as mock_set,
        patch_set_status as mock_status,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_not_awaited()
    # Only the chunk-wide default-to-FAILED sweep fires -- an unrecognized
    # tag title is never overwritten to anything else.
    mock_status.assert_awaited_once_with(
        ["entry-1"], ClassificationStatus.FAILED, MODEL_NAME, "db-session"
    )


async def test_classify_and_tag_news_entries_marks_out_of_range_index_as_failed():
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
        patch_set_status,
    ) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag as mock_set,
        patch_set_status as mock_status,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_not_awaited()
    # An out-of-range index can't be tied back to a specific entry, so only
    # the chunk-wide default-to-FAILED sweep fires.
    mock_status.assert_awaited_once_with(
        ["entry-1"], ClassificationStatus.FAILED, MODEL_NAME, "db-session"
    )


async def test_classify_and_tag_news_entries_marks_uncovered_entry_as_failed():
    """If the LLM's response simply never mentions an entry's index (fewer
    articles than requested, not just an out-of-range one), that entry must
    still end up FAILED rather than silently keeping whatever status it had
    before this run."""
    entries = [
        make_entry("entry-1", "Local team wins championship"),
        make_entry("entry-2", "A story about nothing in particular"),
    ]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[ArticleTag(index=0, tag="Football")]  # entry-2 never mentioned
    )

    (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag,
        patch_set_status,
    ) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag,
        patch_set_status as mock_status,
    ):
        await classify_and_tag_news_entries(["entry-1", "entry-2"], "db-session")

    mock_status.assert_any_await(
        ["entry-1", "entry-2"], ClassificationStatus.FAILED, MODEL_NAME, "db-session"
    )
    mock_status.assert_awaited_with(
        ["entry-1"], ClassificationStatus.CLASSIFIED, MODEL_NAME, "db-session"
    )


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
        patch_set_status,
    ) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        patch_select_tags,
        patch_select_entries,
        patch_select_categories,
        patch_classify,
        patch_set_tag,
        patch_set_status,
        caplog.at_level(logging.INFO, logger="api.domains.news.service.tagging"),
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

    async def classify_titles_side_effect(
        chunk_entries, _tags, _category_name_by_id, _known_entities, _regions
    ):
        return ClassificationResult(
            articles=[
                ArticleTag(index=i, tag="Football") for i in range(len(chunk_entries))
            ]
        )

    entry_ids = [entry.id for entry in entries]
    with (
        patch(
            "api.domains.news.service.tagging.pipeline.list_tags",
            AsyncMock(return_value=tags),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.select_news_entries_by_ids",
            AsyncMock(return_value=entries),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.list_tag_categories",
            AsyncMock(return_value=categories),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.classify_titles",
            AsyncMock(side_effect=classify_titles_side_effect),
        ) as mock_classify,
        patch(
            "api.domains.news.service.tagging.pipeline.set_news_entry_tag", AsyncMock()
        ) as mock_set,
        patch(
            "api.domains.news.service.tagging.pipeline.set_news_entries_classification_status",
            AsyncMock(),
        ) as mock_status,
    ):
        await classify_and_tag_news_entries(entry_ids, "db-session")

    assert mock_classify.await_count == 2
    call_sizes = [len(call.args[0]) for call in mock_classify.await_args_list]
    assert call_sizes == [_MAX_ENTRIES_PER_CLASSIFICATION_CALL, 1]

    tagged_entry_ids = {call.args[0] for call in mock_set.await_args_list}
    assert tagged_entry_ids == set(entry_ids)

    classified_entry_ids = {
        call.args[0][0]
        for call in mock_status.await_args_list
        if call.args[1] == ClassificationStatus.CLASSIFIED
    }
    assert classified_entry_ids == set(entry_ids)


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

    async def classify_titles_side_effect(
        chunk_entries, _tags, _category_name_by_id, _known_entities, _regions
    ):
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
        patch(
            "api.domains.news.service.tagging.pipeline.list_tags",
            AsyncMock(return_value=tags),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.select_news_entries_by_ids",
            AsyncMock(return_value=entries),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.list_tag_categories",
            AsyncMock(return_value=categories),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.classify_titles",
            AsyncMock(side_effect=classify_titles_side_effect),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.set_news_entry_tag", AsyncMock()
        ) as mock_set,
        patch(
            "api.domains.news.service.tagging.pipeline.set_news_entries_classification_status",
            AsyncMock(),
        ) as mock_status,
    ):
        await classify_and_tag_news_entries(entry_ids, "db-session")

    # Only the second chunk's single entry got tagged -- the first,
    # cap-sized chunk was left untagged rather than crashing the whole run.
    assert mock_set.await_count == 1

    failed_chunk_ids = entry_ids[:_MAX_ENTRIES_PER_CLASSIFICATION_CALL]
    succeeded_chunk_ids = entry_ids[_MAX_ENTRIES_PER_CLASSIFICATION_CALL:]

    failed_calls = [
        call.args[0]
        for call in mock_status.await_args_list
        if call.args[1] == ClassificationStatus.FAILED
    ]
    assert any(set(ids) == set(failed_chunk_ids) for ids in failed_calls)

    classified_entry_ids = {
        call.args[0][0]
        for call in mock_status.await_args_list
        if call.args[1] == ClassificationStatus.CLASSIFIED
    }
    assert classified_entry_ids == set(succeeded_chunk_ids)


def test_build_prompt_includes_known_entities_block_when_present():
    entries = [make_entry("e1", "Man United complete signing of Baleba")]
    tags = [make_tag("t1", "Football", "c1")]
    prompt = _build_prompt(
        entries, tags, {"c1": "Sports"}, ["Manchester United", "Chelsea"], []
    )

    assert "Known entities:" in prompt
    assert "- Manchester United" in prompt
    assert "- Chelsea" in prompt


def test_build_prompt_omits_known_entities_block_when_empty():
    entries = [make_entry("e1", "Some title")]
    tags = [make_tag("t1", "Football", "c1")]
    prompt = _build_prompt(entries, tags, {"c1": "Sports"}, [], [])

    assert "Known entities:" not in prompt
    assert "Some title" in prompt


def test_build_prompt_includes_content_when_present():
    entries = [
        make_entry("e1", "Local team wins championship", content="Full story here.")
    ]
    tags = [make_tag("t1", "Football", "c1")]

    prompt = _build_prompt(entries, tags, {"c1": "Sports"}, [], [])

    assert "0. Local team wins championship\nFull story here." in prompt


def test_build_prompt_omits_content_line_when_absent():
    entries = [make_entry("e1", "Local team wins championship")]
    tags = [make_tag("t1", "Football", "c1")]

    prompt = _build_prompt(entries, tags, {"c1": "Sports"}, [], [])

    assert prompt.endswith("0. Local team wins championship")


def test_build_prompt_truncates_content_to_cap():
    long_content = "x" * (_CONTENT_TRUNCATION_CHARS + 500)
    entries = [make_entry("e1", "Title", content=long_content)]
    tags = [make_tag("t1", "Football", "c1")]

    prompt = _build_prompt(entries, tags, {"c1": "Sports"}, [], [])

    assert ("x" * _CONTENT_TRUNCATION_CHARS) in prompt
    assert ("x" * (_CONTENT_TRUNCATION_CHARS + 1)) not in prompt


def test_build_prompt_includes_regions_block_when_present():
    entries = [make_entry("e1", "Some title")]
    tags = [make_tag("t1", "Football", "c1")]
    regions = [
        RegionItem(id="r1", name="France", kind=RegionKind.COUNTRY, parent_id=None)
    ]

    prompt = _build_prompt(entries, tags, {"c1": "Sports"}, [], regions)

    assert "Regions:" in prompt
    assert "- France (country)" in prompt


def test_build_prompt_lists_regions_by_kind_without_hierarchy():
    """Tags are independent (KER-149): the LLM sees each region's kind,
    not which area or alliance it belongs to."""
    entries = [make_entry("e1", "Some title")]
    tags = [make_tag("t1", "Football", "c1")]
    regions = [
        RegionItem(id="r1", name="France", kind=RegionKind.COUNTRY, parent_id="r9"),
        RegionItem(id="r2", name="EU", kind=RegionKind.ALLIANCE, parent_id=None),
    ]

    prompt = _build_prompt(entries, tags, {"c1": "Sports"}, [], regions)

    assert "- France (country)\n- EU (alliance)" in prompt
    assert "part of" not in prompt


def test_build_prompt_omits_regions_block_when_empty():
    entries = [make_entry("e1", "Some title")]
    tags = [make_tag("t1", "Football", "c1")]

    prompt = _build_prompt(entries, tags, {"c1": "Sports"}, [], [])

    assert "Regions:" not in prompt


def test_article_tag_carries_entities_and_defaults_to_empty():
    assert ArticleTag(index=0, tag="Football").entities == []
    parsed = ClassificationResult(
        articles=[{"index": 0, "tag": "Football", "entities": ["Manchester United"]}]
    )
    assert parsed.articles[0].entities == ["Manchester United"]


def test_article_tag_carries_regions_and_defaults_to_empty():
    assert ArticleTag(index=0, tag="Football").regions == []
    parsed = ClassificationResult(
        articles=[
            {
                "index": 0,
                "tag": "Football",
                "regions": [{"name": "France", "role": "subject"}],
            }
        ]
    )
    assert parsed.articles[0].regions == [
        RegionTag(name="France", role=RegionRole.SUBJECT)
    ]


def test_article_tag_carries_rejected_and_defaults_to_false():
    assert ArticleTag(index=0, tag="Football").rejected is False
    parsed = ClassificationResult(
        articles=[{"index": 0, "tag": None, "rejected": True}]
    )
    assert parsed.articles[0].rejected is True


def test_build_output_type_carries_rejected_and_defaults_to_false():
    output_type = _build_output_type(["Football"], ["France"])

    parsed = output_type.model_validate(
        {
            "articles": [
                {"index": 0, "tag": None, "rejected": True},
                {"index": 1, "tag": "Football"},
            ]
        }
    )

    assert parsed.articles[0].rejected is True
    assert parsed.articles[1].rejected is False


def test_system_prompt_instructs_rejecting_quizzes_polls_and_live_coverage():
    """Guards the KER-100 instruction against being dropped in a later
    prompt rewrite -- the LLM only sets `rejected` because the prompt tells
    it when to."""
    prompt = _SYSTEM_PROMPT.lower()
    assert '"rejected"' in prompt
    assert "quiz" in prompt
    assert "poll" in prompt
    assert "live" in prompt


async def test_classify_titles_threads_known_entities_into_the_prompt():
    from api.domains.news.service.tagging.classifier import classify_titles

    entries = [make_entry("e1", "Antonelli penalty at Italian GP")]
    tags = [make_tag("t1", "Motorsport", "c1")]

    fake_output = MagicMock()
    fake_output.output.articles = [
        ArticleTag(index=0, tag="Motorsport", entities=["Kimi Antonelli"])
    ]
    fake_agent = MagicMock()
    fake_agent.run = AsyncMock(return_value=fake_output)

    with patch(
        "api.domains.news.service.tagging.classifier._get_agent",
        return_value=fake_agent,
    ):
        await classify_titles(entries, tags, {"c1": "Motorsport"}, ["Formula 1"], [])

    prompt_arg = fake_agent.run.await_args.args[0]
    assert "Known entities:" in prompt_arg
    assert "- Formula 1" in prompt_arg


async def test_classify_titles_threads_regions_into_the_prompt():
    from api.domains.news.service.tagging.classifier import classify_titles

    entries = [make_entry("e1", "France raises retirement age")]
    tags = [make_tag("t1", "Politics", "c1")]
    regions = [
        RegionItem(id="r1", name="France", kind=RegionKind.COUNTRY, parent_id=None)
    ]

    fake_output = MagicMock()
    fake_output.output.articles = [
        ArticleTag(
            index=0,
            tag="Politics",
            regions=[RegionTag(name="France", role=RegionRole.SUBJECT)],
        )
    ]
    fake_agent = MagicMock()
    fake_agent.run = AsyncMock(return_value=fake_output)

    with patch(
        "api.domains.news.service.tagging.classifier._get_agent",
        return_value=fake_agent,
    ):
        await classify_titles(entries, tags, {"c1": "Politics"}, [], regions)

    prompt_arg = fake_agent.run.await_args.args[0]
    assert "Regions:" in prompt_arg
    assert "- France (country)" in prompt_arg


def test_clean_entity_names_strips_dedupes_and_caps():
    raw = [
        "  Manchester United  ",
        "manchester united",  # case-insensitive dup of the above
        "",  # blank
        "   ",  # whitespace-only
        "Chelsea",
        "Arsenal",
        "Liverpool",
        "Tottenham",
        "Everton",  # 6th distinct -> dropped by the cap of 5
    ]
    assert _clean_entity_names(raw) == [
        "Manchester United",
        "Chelsea",
        "Arsenal",
        "Liverpool",
        "Tottenham",
    ]


def test_clean_region_tags_dedupes_and_caps():
    raw = [
        RegionTag(name="France", role=RegionRole.SUBJECT),
        RegionTag(name="France", role=RegionRole.MENTIONED),  # dup name -> dropped
        RegionTag(name="EU", role=RegionRole.INVOLVED),
        RegionTag(name="Spain", role=RegionRole.MENTIONED),
        RegionTag(name="Germany", role=RegionRole.MENTIONED),
        RegionTag(name="Italy", role=RegionRole.MENTIONED),
        RegionTag(name="Greece", role=RegionRole.MENTIONED),  # 6th distinct -> capped
    ]

    cleaned = _clean_region_tags(raw)

    assert [r.name for r in cleaned] == ["France", "EU", "Spain", "Germany", "Italy"]
    assert cleaned[0].role == RegionRole.SUBJECT


def _patch_entity_layer(*, vocab=None, id_map=None):
    """Patches the three entity functions (`crud.entry_entities`, plus
    taxonomy's `ensure_entities`) the tagging pipeline calls.
    Returns (select_names, get_or_create, link) patchers."""
    return (
        patch(
            "api.domains.news.service.tagging.pipeline.select_entity_names_by_link_count",
            AsyncMock(return_value=vocab if vocab is not None else []),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.ensure_entities",
            AsyncMock(return_value=id_map if id_map is not None else {}),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.link_entities_to_news_entry",
            AsyncMock(),
        ),
    )


def _patch_region_layer(*, catalog=None):
    """Patches the two region functions (taxonomy's `list_regions`,
    `crud.entry_regions`) the tagging pipeline calls.
    Returns (select_regions, link) patchers."""
    return (
        patch(
            "api.domains.news.service.tagging.pipeline.list_regions",
            AsyncMock(return_value=catalog if catalog is not None else []),
        ),
        patch(
            "api.domains.news.service.tagging.pipeline.link_regions_to_news_entry",
            AsyncMock(),
        ),
    )


async def test_classify_and_tag_persists_entities_for_a_matched_article():
    entries = [make_entry("entry-1", "Man United complete signing of Baleba")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[
            ArticleTag(
                index=0,
                tag="Football",
                entities=["Manchester United", "Carlos Baleba"],
            )
        ]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    p_vocab, p_goce, p_link = _patch_entity_layer(
        vocab=["Chelsea"],
        id_map={"Manchester United": "ent-1", "Carlos Baleba": "ent-2"},
    )
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag,
        p_status,
        p_vocab as mock_vocab,
        p_goce as mock_goce,
        p_link as mock_link,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_vocab.assert_awaited_once_with(500, "db-session")
    mock_goce.assert_awaited_once_with(
        ["Manchester United", "Carlos Baleba"], "db-session"
    )
    mock_link.assert_awaited_once_with("entry-1", ["ent-1", "ent-2"], "db-session")


async def test_classify_and_tag_persists_entities_even_when_tag_is_none():
    entries = [make_entry("entry-1", "Greenland truth commission")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[ArticleTag(index=0, tag=None, entities=["Greenland"])]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    p_vocab, p_goce, p_link = _patch_entity_layer(id_map={"Greenland": "ent-1"})
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag,
        p_status as mock_status,
        p_vocab,
        p_goce as mock_goce,
        p_link as mock_link,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_goce.assert_awaited_once_with(["Greenland"], "db-session")
    mock_link.assert_awaited_once_with("entry-1", ["ent-1"], "db-session")
    mock_status.assert_awaited_with(
        ["entry-1"], ClassificationStatus.UNCATEGORIZED, MODEL_NAME, "db-session"
    )


async def test_classify_and_tag_entity_failure_does_not_affect_tagging():
    entries = [make_entry("entry-1", "Local team wins championship")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[ArticleTag(index=0, tag="Football", entities=["Some Team"])]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    p_vocab, _p_goce, p_link = _patch_entity_layer()
    p_goce_raises = patch(
        "api.domains.news.service.tagging.pipeline.ensure_entities",
        AsyncMock(side_effect=RuntimeError("db exploded")),
    )
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag as mock_set,
        p_status as mock_status,
        p_vocab,
        p_goce_raises,
        p_link,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_awaited_once_with("entry-1", "tag-1", "db-session")
    mock_status.assert_awaited_with(
        ["entry-1"], ClassificationStatus.CLASSIFIED, MODEL_NAME, "db-session"
    )


async def test_classify_and_tag_survives_vocabulary_load_failure():
    entries = [make_entry("entry-1", "Local team wins championship")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[ArticleTag(index=0, tag="Football", entities=[])]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    p_vocab_raises = patch(
        "api.domains.news.service.tagging.pipeline.select_entity_names_by_link_count",
        AsyncMock(side_effect=RuntimeError("db exploded")),
    )
    _p_v, p_goce, p_link = _patch_entity_layer()
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag as mock_set,
        p_status,
        p_vocab_raises,
        p_goce,
        p_link,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_awaited_once_with("entry-1", "tag-1", "db-session")


def test_build_output_type_accepts_catalog_region_with_role():
    output_type = _build_output_type(["Football"], ["France", "EU"])

    parsed = output_type.model_validate(
        {
            "articles": [
                {
                    "index": 0,
                    "tag": "Football",
                    "regions": [{"name": "France", "role": "subject"}],
                }
            ]
        }
    )

    assert parsed.articles[0].regions[0].name == "France"
    assert parsed.articles[0].regions[0].role == RegionRole.SUBJECT


def test_build_output_type_rejects_region_name_outside_catalog():
    output_type = _build_output_type(["Football"], ["France", "EU"])

    with pytest.raises(ValidationError):
        output_type.model_validate(
            {
                "articles": [
                    {
                        "index": 0,
                        "tag": "Football",
                        "regions": [{"name": "Atlantis", "role": "subject"}],
                    }
                ]
            }
        )


def test_build_output_type_handles_empty_region_catalog():
    output_type = _build_output_type(["Football"], [])

    parsed = output_type.model_validate({"articles": [{"index": 0, "tag": "Football"}]})

    assert parsed.articles[0].regions == []


async def test_classify_and_tag_persists_regions_for_a_matched_article():
    entries = [make_entry("entry-1", "France raises retirement age")]
    tags = [make_tag("tag-1", "Politics", "cat-1")]
    categories = [make_category("cat-1", "Politics")]
    classification = ClassificationResult(
        articles=[
            ArticleTag(
                index=0,
                tag="Politics",
                regions=[RegionTag(name="France", role=RegionRole.SUBJECT)],
            )
        ]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    catalog = [
        RegionItem(
            id="region-1", name="France", kind=RegionKind.COUNTRY, parent_id=None
        )
    ]
    p_catalog, p_link = _patch_region_layer(catalog=catalog)
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag,
        p_status,
        p_catalog,
        p_link as mock_link,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_link.assert_awaited_once_with(
        "entry-1", {"region-1": RegionRole.SUBJECT}, "db-session"
    )


async def test_classify_and_tag_leaves_areas_out_of_the_llm_catalog():
    """Areas only group countries (KER-149): they never reach the LLM's
    catalog, so it can't tag them -- and one returned anyway is skipped
    like any other unknown name."""
    entries = [make_entry("entry-1", "Heatwave grips southern Europe")]
    tags = [make_tag("tag-1", "Weather", "cat-1")]
    categories = [make_category("cat-1", "Science")]
    classification = ClassificationResult(
        articles=[
            ArticleTag(
                index=0,
                tag="Weather",
                regions=[
                    RegionTag(name="Europe", role=RegionRole.SUBJECT),
                    RegionTag(name="Spain", role=RegionRole.SUBJECT),
                ],
            )
        ]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    spain = RegionItem(
        id="region-spain", name="Spain", kind=RegionKind.COUNTRY, parent_id="area-1"
    )
    europe = RegionItem(
        id="area-1", name="Europe", kind=RegionKind.AREA, parent_id=None
    )
    p_catalog, p_link = _patch_region_layer(catalog=[europe, spain])
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify as mock_classify,
        p_set_tag,
        p_status,
        p_catalog,
        p_link as mock_link,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    assert mock_classify.await_args.args[4] == [spain]
    mock_link.assert_awaited_once_with(
        "entry-1", {"region-spain": RegionRole.SUBJECT}, "db-session"
    )


async def test_classify_and_tag_persists_regions_even_when_tag_is_none():
    entries = [make_entry("entry-1", "Greenland truth commission")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[
            ArticleTag(
                index=0,
                tag=None,
                regions=[RegionTag(name="Greenland", role=RegionRole.SUBJECT)],
            )
        ]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    catalog = [
        RegionItem(
            id="region-1", name="Greenland", kind=RegionKind.COUNTRY, parent_id=None
        )
    ]
    p_catalog, p_link = _patch_region_layer(catalog=catalog)
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag,
        p_status as mock_status,
        p_catalog,
        p_link as mock_link,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_link.assert_awaited_once_with(
        "entry-1", {"region-1": RegionRole.SUBJECT}, "db-session"
    )
    mock_status.assert_awaited_with(
        ["entry-1"], ClassificationStatus.UNCATEGORIZED, MODEL_NAME, "db-session"
    )


async def test_classify_and_tag_region_failure_does_not_affect_tagging():
    entries = [make_entry("entry-1", "Local team wins championship")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[
            ArticleTag(
                index=0,
                tag="Football",
                regions=[RegionTag(name="France", role=RegionRole.SUBJECT)],
            )
        ]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    catalog = [
        RegionItem(
            id="region-1", name="France", kind=RegionKind.COUNTRY, parent_id=None
        )
    ]
    p_catalog, _p_link = _patch_region_layer(catalog=catalog)
    p_link_raises = patch(
        "api.domains.news.service.tagging.pipeline.link_regions_to_news_entry",
        AsyncMock(side_effect=RuntimeError("db exploded")),
    )
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag as mock_set,
        p_status as mock_status,
        p_catalog,
        p_link_raises,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_awaited_once_with("entry-1", "tag-1", "db-session")
    mock_status.assert_awaited_with(
        ["entry-1"], ClassificationStatus.CLASSIFIED, MODEL_NAME, "db-session"
    )


async def test_classify_and_tag_survives_region_catalog_load_failure():
    entries = [make_entry("entry-1", "Local team wins championship")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[ArticleTag(index=0, tag="Football", regions=[])]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    p_catalog_raises = patch(
        "api.domains.news.service.tagging.pipeline.list_regions",
        AsyncMock(side_effect=RuntimeError("db exploded")),
    )
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag as mock_set,
        p_status,
        p_catalog_raises,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set.assert_awaited_once_with("entry-1", "tag-1", "db-session")


async def test_classify_and_tag_skips_unknown_region_name_from_llm(caplog):
    entries = [make_entry("entry-1", "A story")]
    tags = [make_tag("tag-1", "Politics", "cat-1")]
    categories = [make_category("cat-1", "Politics")]
    classification = ClassificationResult(
        articles=[
            ArticleTag(
                index=0,
                tag="Politics",
                regions=[RegionTag(name="Atlantis", role=RegionRole.SUBJECT)],
            )
        ]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    catalog = [
        RegionItem(
            id="region-1", name="France", kind=RegionKind.COUNTRY, parent_id=None
        )
    ]
    p_catalog, p_link = _patch_region_layer(catalog=catalog)
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag,
        p_status,
        p_catalog,
        p_link as mock_link,
        caplog.at_level(logging.WARNING, logger="api.domains.news.service.tagging"),
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_link.assert_not_awaited()
    assert any("Atlantis" in record.getMessage() for record in caplog.records)


async def test_classify_and_tag_marks_rejected_article_uncategorized_even_with_a_tag():
    """KER-100: quizzes, polls and live coverage are flagged `rejected` by
    the LLM. A rejected article stays untagged even if the LLM also picked a
    tag -- the user feed only serves tagged entries, so this keeps it out."""
    entries = [make_entry("entry-1", "Live: Arsenal v Chelsea - updates")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[ArticleTag(index=0, tag="Football", rejected=True)]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag as mock_set_tag,
        p_status as mock_status,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_set_tag.assert_not_awaited()
    mock_status.assert_awaited_with(
        ["entry-1"], ClassificationStatus.UNCATEGORIZED, MODEL_NAME, "db-session"
    )


async def test_classify_and_tag_skips_entities_and_regions_for_rejected_article():
    """Rejected articles must not feed the known-entity vocabulary (it is
    built from the most-linked entities) or region links."""
    entries = [make_entry("entry-1", "Quiz: How well do you know Spain?")]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[
            ArticleTag(
                index=0,
                tag=None,
                rejected=True,
                entities=["Spain"],
                regions=[RegionTag(name="Spain", role=RegionRole.SUBJECT)],
            )
        ]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    p_vocab, p_goce, p_link_entities = _patch_entity_layer(id_map={"Spain": "ent-1"})
    catalog = [
        RegionItem(id="region-1", name="Spain", kind=RegionKind.COUNTRY, parent_id=None)
    ]
    p_catalog, p_link_regions = _patch_region_layer(catalog=catalog)
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag,
        p_status as mock_status,
        p_vocab,
        p_goce as mock_goce,
        p_link_entities as mock_link_entities,
        p_catalog,
        p_link_regions as mock_link_regions,
    ):
        await classify_and_tag_news_entries(["entry-1"], "db-session")

    mock_goce.assert_not_awaited()
    mock_link_entities.assert_not_awaited()
    mock_link_regions.assert_not_awaited()
    mock_status.assert_awaited_with(
        ["entry-1"], ClassificationStatus.UNCATEGORIZED, MODEL_NAME, "db-session"
    )


async def test_classify_and_tag_still_tags_non_rejected_articles_in_the_same_chunk():
    entries = [
        make_entry("entry-1", "Live: Arsenal v Chelsea - updates"),
        make_entry("entry-2", "Arsenal beat Chelsea 2-1"),
    ]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[
            ArticleTag(index=0, tag=None, rejected=True),
            ArticleTag(index=1, tag="Football"),
        ]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag as mock_set_tag,
        p_status as mock_status,
    ):
        await classify_and_tag_news_entries(["entry-1", "entry-2"], "db-session")

    mock_set_tag.assert_awaited_once_with("entry-2", "tag-1", "db-session")
    mock_status.assert_any_await(
        ["entry-1"], ClassificationStatus.UNCATEGORIZED, MODEL_NAME, "db-session"
    )
    mock_status.assert_any_await(
        ["entry-2"], ClassificationStatus.CLASSIFIED, MODEL_NAME, "db-session"
    )


async def test_classify_and_tag_logs_rejected_count(caplog):
    entries = [
        make_entry("entry-1", "Quiz: How well do you know this week's news?"),
        make_entry("entry-2", "A story about nothing in particular"),
    ]
    tags = [make_tag("tag-1", "Football", "cat-1")]
    categories = [make_category("cat-1", "Sports")]
    classification = ClassificationResult(
        articles=[
            ArticleTag(index=0, tag=None, rejected=True),
            ArticleTag(index=1, tag=None),
        ]
    )
    (p_tags, p_entries, p_cats, p_classify, p_set_tag, p_status) = patch_dependencies(
        tags=tags, entries=entries, categories=categories, classification=classification
    )
    with (
        p_tags,
        p_entries,
        p_cats,
        p_classify,
        p_set_tag,
        p_status,
        caplog.at_level(logging.INFO, logger="api.domains.news.service.tagging"),
    ):
        await classify_and_tag_news_entries(["entry-1", "entry-2"], "db-session")

    [summary] = [
        message
        for record in caplog.records
        if (message := record.getMessage()).startswith("Classified")
    ]
    assert "untagged: 2" in summary
    assert "rejected: 1" in summary
