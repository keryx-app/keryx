"""Unit tests for the news-grouping join/merge algorithm
(api/services/grouping.py). All data access and the Voyage/Anthropic calls
are mocked -- exercising them for real means calling live external APIs,
which unit tests must never do.
"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from api.crud.news_groups import EmbeddingCandidateItem, NewsEntryGroupingInfo
from api.services.grouping import (
    _EMBEDDING_CONTENT_TRUNCATION_CHARS,
    _cosine_similarity,
    _embedding_text,
    group_news_entry,
)
from infrastructure.models.news import ClassificationStatus


def make_info(
    tag_id="tag-1",
    status=ClassificationStatus.CLASSIFIED,
    title="EU offers Canada associate membership",
    content=None,
) -> NewsEntryGroupingInfo:
    return NewsEntryGroupingInfo(
        id="entry-1",
        title=title,
        content=content,
        ingested_at=datetime(2026, 1, 5, tzinfo=UTC),
        classification_status=status,
        tag_id=tag_id,
    )


def make_candidate(id_, title, embedding, group_id=None) -> EmbeddingCandidateItem:
    return EmbeddingCandidateItem(
        id=id_, title=title, embedding=embedding, group_id=group_id
    )


def patch_all(
    *,
    info,
    candidates,
    embedding=None,
    oldest_group_id="group-oldest",
    member_titles=None,
    generated_title="Synthesized title",
):
    return (
        patch(
            "api.services.grouping.select_news_entry_grouping_info",
            AsyncMock(return_value=info),
        ),
        patch(
            "api.services.grouping.generate_embedding",
            AsyncMock(return_value=embedding if embedding is not None else [1.0, 0.0]),
        ),
        patch("api.services.grouping.set_news_entry_embedding", AsyncMock()),
        patch(
            "api.services.grouping.select_embedding_candidates",
            AsyncMock(return_value=candidates),
        ),
        patch(
            "api.services.grouping.create_news_group",
            AsyncMock(return_value="group-new"),
        ),
        patch("api.services.grouping.add_entries_to_group", AsyncMock()),
        patch("api.services.grouping.merge_news_groups", AsyncMock()),
        patch(
            "api.services.grouping.select_oldest_group_id",
            AsyncMock(return_value=oldest_group_id),
        ),
        patch(
            "api.services.grouping.select_news_group_member_titles",
            AsyncMock(return_value=member_titles if member_titles is not None else []),
        ),
        patch("api.services.grouping.update_news_group_title", AsyncMock()),
        patch(
            "api.services.grouping.generate_group_title",
            AsyncMock(return_value=generated_title),
        ),
    )


@pytest.fixture(autouse=True)
def story_mirror():
    """Mocks the story/update mirror (api/crud/stories.py) for every test,
    so tests that only enter some of `patch_all`'s patches never reach the
    real data access."""
    with (
        patch(
            "api.services.grouping.upsert_standalone_story_update", AsyncMock()
        ) as standalone,
        patch(
            "api.services.grouping.sync_story_update_with_group", AsyncMock()
        ) as sync,
        patch(
            "api.services.grouping.update_story_update_headline", AsyncMock()
        ) as headline,
    ):
        yield {"standalone": standalone, "sync": sync, "headline": headline}


async def test_group_news_entry_skips_entries_that_are_not_classified(story_mirror):
    info = make_info(status=ClassificationStatus.UNCATEGORIZED)
    patches = patch_all(info=info, candidates=[])
    with patches[0], patches[1] as mock_embed:
        await group_news_entry("entry-1", "db-session")

    mock_embed.assert_not_awaited()
    story_mirror["standalone"].assert_not_awaited()


async def test_group_news_entry_skips_entries_without_a_tag(story_mirror):
    info = make_info(tag_id=None)
    patches = patch_all(info=info, candidates=[])
    with patches[0], patches[1] as mock_embed:
        await group_news_entry("entry-1", "db-session")

    mock_embed.assert_not_awaited()
    story_mirror["standalone"].assert_not_awaited()


async def test_group_news_entry_embeds_but_creates_no_group_when_no_matches(
    story_mirror,
):
    info = make_info()
    candidates = [make_candidate("c1", "Unrelated story", [0.0, 1.0])]  # orthogonal
    patches = patch_all(info=info, candidates=candidates, embedding=[1.0, 0.0])
    with (
        patches[0],
        patches[1],
        patches[2] as mock_set_embedding,
        patches[3],
        patches[4] as mock_create,
    ):
        await group_news_entry("entry-1", "db-session")

    mock_set_embedding.assert_awaited_once_with("entry-1", [1.0, 0.0], "db-session")
    mock_create.assert_not_awaited()
    story_mirror["standalone"].assert_awaited_once_with(
        "entry-1", "tag-1", "db-session"
    )
    story_mirror["sync"].assert_not_awaited()


async def test_group_news_entry_creates_a_new_group_from_bare_matches(story_mirror):
    info = make_info()
    candidates = [
        make_candidate("c1", "EU chief backs Canada plan", [1.0, 0.0], group_id=None)
    ]
    patches = patch_all(
        info=info,
        candidates=candidates,
        embedding=[1.0, 0.0],
        member_titles=[
            "EU offers Canada associate membership",
            "EU chief backs Canada plan",
        ],
    )
    with (
        patches[0],
        patches[1],
        patches[2],
        patches[3],
        patches[4] as mock_create,
        patches[5] as mock_add,
        patches[6] as mock_merge,
        patches[7],
        patches[8],
        patches[9] as mock_update_title,
        patches[10] as mock_generate_title,
    ):
        await group_news_entry("entry-1", "db-session")

    mock_create.assert_awaited_once_with(
        "EU offers Canada associate membership",
        "tag-1",
        ["entry-1", "c1"],
        "db-session",
    )
    mock_add.assert_not_awaited()
    mock_merge.assert_not_awaited()
    mock_generate_title.assert_awaited_once_with(
        ["EU offers Canada associate membership", "EU chief backs Canada plan"]
    )
    mock_update_title.assert_awaited_once_with(
        "group-new", "Synthesized title", "db-session"
    )
    story_mirror["sync"].assert_awaited_once_with("group-new", "db-session")
    story_mirror["headline"].assert_awaited_once_with(
        "group-new", "Synthesized title", "db-session"
    )


async def test_group_news_entry_joins_a_single_existing_group(story_mirror):
    info = make_info()
    candidates = [
        make_candidate(
            "c1", "EU chief backs Canada plan", [1.0, 0.0], group_id="group-a"
        )
    ]
    # oldest_group_id must resolve to the entry's one matched group ("group-a")
    # -- otherwise the code would see a mismatch between the matched group
    # and the "oldest" one and incorrectly treat it as a merge.
    patches = patch_all(
        info=info,
        candidates=candidates,
        embedding=[1.0, 0.0],
        oldest_group_id="group-a",
    )
    with (
        patches[0],
        patches[1],
        patches[2],
        patches[3],
        patches[4] as mock_create,
        patches[5] as mock_add,
        patches[6] as mock_merge,
        patches[7] as mock_oldest,
        patches[8],
        patches[9] as mock_update_title,
        patches[10],
    ):
        await group_news_entry("entry-1", "db-session")

    mock_create.assert_not_awaited()
    mock_oldest.assert_awaited_once_with(["group-a"], "db-session")
    mock_merge.assert_not_awaited()
    mock_add.assert_awaited_once_with("group-a", ["entry-1"], "db-session")
    mock_update_title.assert_awaited_once()
    story_mirror["sync"].assert_awaited_once_with("group-a", "db-session")


async def test_group_news_entry_merges_two_matched_groups_into_the_oldest(
    story_mirror,
):
    info = make_info()
    candidates = [
        make_candidate("c1", "Title from group A", [1.0, 0.0], group_id="group-a"),
        make_candidate("c2", "Title from group B", [1.0, 0.0], group_id="group-b"),
    ]
    patches = patch_all(
        info=info,
        candidates=candidates,
        embedding=[1.0, 0.0],
        oldest_group_id="group-a",
    )
    with (
        patches[0],
        patches[1],
        patches[2],
        patches[3],
        patches[4] as mock_create,
        patches[5] as mock_add,
        patches[6] as mock_merge,
        patches[7] as mock_oldest,
        patches[8],
        patches[9],
        patches[10],
    ):
        await group_news_entry("entry-1", "db-session")

    mock_create.assert_not_awaited()
    # select_oldest_group_id is called with the matched group ids (order not
    # guaranteed from a set) and the db session.
    args = mock_oldest.await_args.args
    assert set(args[0]) == {"group-a", "group-b"}
    assert args[1] == "db-session"
    mock_merge.assert_awaited_once_with("group-a", ["group-b"], "db-session")
    mock_add.assert_awaited_once_with("group-a", ["entry-1"], "db-session")
    story_mirror["sync"].assert_awaited_once_with("group-a", "db-session")


def test_cosine_similarity_of_identical_vectors_is_one():
    assert _cosine_similarity([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]) == 1.0


def test_cosine_similarity_of_orthogonal_vectors_is_zero():
    assert _cosine_similarity([1.0, 0.0], [0.0, 1.0]) == 0.0


def test_cosine_similarity_handles_a_zero_vector_without_dividing_by_zero():
    assert _cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_embedding_text_appends_truncated_content_when_present():
    long_content = "x" * (_EMBEDDING_CONTENT_TRUNCATION_CHARS + 500)

    text = _embedding_text("A headline", long_content)

    assert text == "A headline\n" + ("x" * _EMBEDDING_CONTENT_TRUNCATION_CHARS)


def test_embedding_text_falls_back_to_title_only_when_content_is_absent():
    assert _embedding_text("A headline", None) == "A headline"
