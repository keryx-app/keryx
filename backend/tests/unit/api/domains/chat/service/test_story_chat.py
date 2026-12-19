"""Unit tests for api/domains/chat/service/story_chat.py.

The model is a pydantic-ai `FunctionModel`; the limits check, the stories
reads, the embedding client and the log write are faked.
"""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, patch

import pytest
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from api.domains.chat.service import story_chat as module
from api.domains.chat.service.errors import (
    ChatCutOff,
    ChatQuestionMissing,
    ChatUnavailable,
    StoryUnavailable,
)
from api.domains.chat.service.story_chat import answer_story_question, story_chat
from api.domains.chat.types import ChatDelta, ChatDone
from api.platform.llm import HAIKU_MODEL, ChatTurn
from api.platform.settings import get_app_settings, get_chat_settings
from tests.fakes import FakeEmbeddingClient, use_embedding_client
from tests.unit.api.domains.chat.factories import article, context

USER = uuid.uuid4()
QUESTION = [ChatTurn(role="user", text="Why did Germany object?")]


@asynccontextmanager
async def _sessions():
    yield "stream-session"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    """Claude, not the canned test answer: integration tests turn test
    endpoints on, and CI runs both suites in one process."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic-key")
    monkeypatch.delenv("ENABLE_TEST_ENDPOINTS", raising=False)
    get_app_settings.cache_clear()
    get_chat_settings.cache_clear()
    story_chat.cache_clear()
    yield
    story_chat.cache_clear()
    get_chat_settings.cache_clear()
    get_app_settings.cache_clear()


def _story():
    return context(
        [
            ("Talks stall", [article("x", day=10, publisher="Politico")]),
            ("Germany relents", [article("y", day=16, publisher="Handelsblatt")]),
            ("Deal agreed", [article("z", day=18, has_text=False)]),
        ]
    )


TEXTS = {"x": "Five countries rejected the draft.", "y": "Berlin won a safeguard."}


@pytest.fixture
def fakes():
    """Patches the domain's collaborators; yields them by name."""
    texts = AsyncMock(
        side_effect=lambda story_id, article_id, db: TEXTS.get(article_id)
    )
    with (
        patch.object(
            module, "check_chat_allowance", AsyncMock(return_value=7)
        ) as allow,
        patch.object(
            module, "get_story_chat_context", AsyncMock(return_value=_story())
        ),
        patch.object(module, "get_story_article_text", texts),
        patch.object(module, "insert_chat_message", AsyncMock()) as log,
    ):
        yield {"allowance": allow, "texts": texts, "log": log}


def _model(*responses):
    """A model that plays `responses` in order, one per request: a list of
    text chunks, a `DeltaToolCall` dict, or an exception to raise after the
    chunks before it."""
    calls = []

    async def stream(messages, info) -> AsyncIterator:
        calls.append((messages, info))
        response = responses[len(calls) - 1]
        if isinstance(response, dict):
            yield response
            return
        for chunk in response:
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk

    return FunctionModel(stream_function=stream), calls


async def _run(model, conversation=QUESTION):
    answer = await answer_story_question(
        USER, "story-1", conversation, db="request-session", sessions=_sessions
    )
    with story_chat().agent.override(model=model):
        return [event async for event in answer]


async def test_streams_the_answer_then_its_citations_and_logs_it(fakes):
    model, calls = _model(["Berlin feared ", "supply loss [a2]. ", "Made up [a9]."])

    events = await _run(model)

    assert events[:-1] == [
        ChatDelta(text="Berlin feared "),
        ChatDelta(text="supply loss [a2]. "),
        ChatDelta(text="Made up [a9]."),
    ]
    done = events[-1]
    assert isinstance(done, ChatDone)
    assert done.remaining_today == 7
    assert [(c.ref, c.article_id, c.publisher) for c in done.citations] == [
        ("a2", "y", "Handelsblatt")
    ]

    record = fakes["log"].await_args.args[0]
    assert fakes["log"].await_args.args[1] == "stream-session"
    assert record.user_id == USER
    assert record.story_id == "story-1"
    assert record.question == "Why did Germany object?"
    assert record.answer == "Berlin feared supply loss [a2]. Made up [a9]."
    assert record.cited_article_ids == ["y"]
    assert record.dropped_citations == 1
    assert record.model == HAIKU_MODEL
    assert record.output_tokens > 0


async def test_sends_the_dossier_as_context_and_the_texts_with_the_question(fakes):
    model, calls = _model(["Fine."])

    await _run(model)

    messages, info = calls[0]
    assert info.instructions.startswith(module.INSTRUCTIONS.strip()[:40])
    assert "# Story: Gas price cap" in info.instructions
    assert "- [a1] Politico, 2026-12-10: Title of x" in info.instructions
    prompt = messages[-1].parts[-1].content
    assert (
        '<article ref="a1">\nFive countries rejected the draft.\n</article>' in prompt
    )
    assert '<article ref="a2">\nBerlin won a safeguard.\n</article>' in prompt
    assert prompt.endswith("Question: Why did Germany object?")
    assert fakes["texts"].await_args_list[0].args == ("story-1", "x", "request-session")


async def test_passes_earlier_turns_and_counts_the_questions(fakes):
    model, calls = _model(["Fine."])
    conversation = [
        ChatTurn(role="user", text="What happened?"),
        ChatTurn(role="assistant", text="A deal [a3]."),
        ChatTurn(role="user", text="Who objected?"),
    ]

    await _run(model, conversation)

    fakes["allowance"].assert_awaited_once()
    assert fakes["allowance"].await_args.args[:2] == (USER, 2)
    messages, _ = calls[0]
    assert messages[0].parts[0].content == "What happened?"
    assert messages[1].parts[0].content == "A deal [a3]."


async def test_read_article_reads_this_storys_article_in_a_new_session(fakes):
    model, calls = _model(
        {
            0: DeltaToolCall(
                name="read_article", json_args='{"ref": "a2"}', tool_call_id="t1"
            )
        },
        ["It won a safeguard [a2]."],
    )

    await _run(model)

    tool_returns = [p for p in calls[1][0][-1].parts if isinstance(p, ToolReturnPart)]
    assert tool_returns[0].content == "Berlin won a safeguard."
    assert fakes["texts"].await_args.args == ("story-1", "y", "stream-session")


async def test_read_article_refuses_refs_outside_the_story(fakes):
    model, calls = _model(
        {
            0: DeltaToolCall(
                name="read_article", json_args='{"ref": "a42"}', tool_call_id="t1"
            )
        },
        ["Our coverage doesn't say."],
    )
    await _run(model)

    tool_returns = [p for p in calls[1][0][-1].parts if isinstance(p, ToolReturnPart)]
    assert tool_returns[0].content == "There is no article a42 in this story."
    stream_reads = [
        c for c in fakes["texts"].await_args_list if c.args[2] == "stream-session"
    ]
    assert stream_reads == []


async def test_read_article_says_when_an_article_has_no_text(fakes):
    model, calls = _model(
        {
            0: DeltaToolCall(
                name="read_article", json_args='{"ref": "a3"}', tool_call_id="t1"
            )
        },
        ["Only the headline [a3]."],
    )

    await _run(model)

    tool_returns = [p for p in calls[1][0][-1].parts if isinstance(p, ToolReturnPart)]
    assert (
        tool_returns[0].content == "Article a3 has no text to read, only its headline."
    )


async def test_the_tool_call_cap_comes_from_settings(monkeypatch):
    monkeypatch.setenv("CHAT_MAX_TOOL_CALLS", "1")
    get_chat_settings.cache_clear()

    assert story_chat().max_tool_calls == 1
    assert story_chat().effort == "low"


async def test_a_failure_before_the_first_chunk_is_unavailable_and_not_logged(fakes):
    model, _ = _model([ModelAPIError(model_name=HAIKU_MODEL, message="overloaded")])

    with pytest.raises(ChatUnavailable):
        await _run(model)

    fakes["log"].assert_not_awaited()


async def test_a_failure_after_the_first_chunk_is_cut_off_and_not_logged(fakes):
    model, _ = _model(
        ["Berlin ", ModelAPIError(model_name=HAIKU_MODEL, message="reset")]
    )

    with pytest.raises(ChatCutOff):
        await _run(model)

    fakes["log"].assert_not_awaited()


async def test_a_missing_story_is_refused_before_any_model_call(fakes):
    with (
        patch.object(module, "get_story_chat_context", AsyncMock(return_value=None)),
        pytest.raises(StoryUnavailable),
    ):
        await answer_story_question(USER, "gone", QUESTION, None, sessions=_sessions)


@pytest.mark.parametrize(
    "conversation",
    [[], [ChatTurn(role="user", text="Q"), ChatTurn(role="assistant", text="A")]],
)
async def test_a_conversation_must_end_with_a_question(fakes, conversation):
    with pytest.raises(ChatQuestionMissing):
        await answer_story_question(
            USER, "story-1", conversation, None, sessions=_sessions
        )

    fakes["allowance"].assert_not_awaited()


def _big_story():
    articles = [article(f"old{i}", day=1 + i, embedding=[0.0, 1.0]) for i in range(6)]
    articles.append(article("match", day=2, embedding=[1.0, 0.0]))
    return context([("Big", articles)])


async def test_a_big_story_embeds_the_question_to_pick_texts(fakes):
    with (
        patch.object(
            module, "get_story_chat_context", AsyncMock(return_value=_big_story())
        ),
        use_embedding_client(FakeEmbeddingClient([1.0, 0.0])) as embeddings,
    ):
        await answer_story_question(USER, "story-1", QUESTION, None, sessions=_sessions)

    embeddings.embed.assert_awaited_once_with("Why did Germany object?")
    read = [call.args[1] for call in fakes["texts"].await_args_list]
    assert read[0] == "match"
    assert len(read) == 3


async def test_if_voyage_fails_the_newest_texts_go_in(fakes):
    client = FakeEmbeddingClient()
    client.embed.side_effect = RuntimeError("voyage down")
    with (
        patch.object(
            module, "get_story_chat_context", AsyncMock(return_value=_big_story())
        ),
        use_embedding_client(client),
    ):
        await answer_story_question(USER, "story-1", QUESTION, None, sessions=_sessions)

    read = [call.args[1] for call in fakes["texts"].await_args_list]
    assert read == ["old5", "old4", "old3"]


async def test_a_small_story_skips_the_embedding(fakes):
    with use_embedding_client(FakeEmbeddingClient()) as embeddings:
        await answer_story_question(USER, "story-1", QUESTION, None, sessions=_sessions)

    embeddings.embed.assert_not_awaited()
