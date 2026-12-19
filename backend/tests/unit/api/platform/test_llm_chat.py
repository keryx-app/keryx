"""Unit tests for `LlmChat` in `api.platform.llm`.

The model is a pydantic-ai `FunctionModel`, so no request leaves the
process. Each stream function plays one model response; the agent loop
calls it again after a tool call.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
from pydantic_ai import (
    ModelRequest,
    ModelResponse,
    RunContext,
    TextPart,
    UserPromptPart,
)
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.messages import ModelMessage, ToolReturnPart
from pydantic_ai.models.function import (
    AgentInfo,
    DeltaToolCall,
    FunctionModel,
)

from api.platform.llm import HAIKU_MODEL, ChatTurn, ChatUsage, LlmChat
from api.platform.settings import get_app_settings


@pytest.fixture(autouse=True)
def _api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic-key")


@dataclass
class Library:
    """Test deps: what the `read` tool returns, and what it was asked for."""

    books: dict[str, str]
    asked: list[str]


async def read(ctx: RunContext[Library], ref: str) -> str:
    """Read one book by its ref."""
    ctx.deps.asked.append(ref)
    return ctx.deps.books.get(ref, "No such book.")


def _streaming(*responses):
    """A stream function that plays `responses` in order, one per model
    request. Each is a list of text chunks, or a `DeltaToolCalls` dict."""
    calls: list[tuple[list[ModelMessage], AgentInfo]] = []

    async def stream(messages: list[ModelMessage], info: AgentInfo) -> AsyncIterator:
        calls.append((messages, info))
        response = responses[len(calls) - 1]
        if isinstance(response, dict):
            yield response
            return
        for chunk in response:
            yield chunk

    return stream, calls


def _chat(**kwargs) -> LlmChat:
    return LlmChat("Answer from the books only.", **kwargs)


async def _answer(chat: LlmChat, stream, **kwargs) -> tuple[list[str], object]:
    with chat.agent.override(model=FunctionModel(stream_function=stream)):
        async with chat.stream("Who is Ishmael?", **kwargs) as answer:
            chunks = [chunk async for chunk in answer]
    return chunks, answer


async def test_streams_the_answer_in_chunks_and_keeps_the_full_text():
    stream, _ = _streaming(["Ishmael ", "is the ", "narrator."])

    chunks, answer = await _answer(_chat(), stream, context="Moby-Dick.")

    assert chunks == ["Ishmael ", "is the ", "narrator."]
    assert answer.text == "Ishmael is the narrator."


async def test_reports_token_usage_when_done():
    stream, _ = _streaming(["The narrator."])

    _, answer = await _answer(_chat(), stream, context="Moby-Dick.")

    assert isinstance(answer.usage, ChatUsage)
    assert answer.usage.output_tokens > 0
    assert answer.usage.cache_read_tokens == 0


async def test_usage_is_none_until_the_answer_ends():
    stream, _ = _streaming(["The ", "narrator."])
    chat = _chat()

    with chat.agent.override(model=FunctionModel(stream_function=stream)):
        async with chat.stream("Who?", context="Moby-Dick.") as answer:
            seen = [answer.usage async for _ in answer]

    assert seen == [None, None]
    assert answer.usage is not None


async def test_sends_the_instructions_then_the_context_as_instructions():
    stream, calls = _streaming(["Fine."])

    await _answer(_chat(), stream, context="Moby-Dick, chapter 1.")

    _, info = calls[0]
    assert info.instructions == "Answer from the books only.\n\nMoby-Dick, chapter 1."


async def test_keeps_the_instructions_when_there_is_history():
    stream, calls = _streaming(["Fine."])
    history = [
        ChatTurn(role="user", text="Who is Ahab?"),
        ChatTurn(role="assistant", text="The captain."),
    ]

    await _answer(_chat(), stream, context="Moby-Dick.", history=history)

    messages, info = calls[0]
    assert "Answer from the books only." in info.instructions
    assert isinstance(messages[0], ModelRequest)
    assert messages[0].parts[0] == UserPromptPart(
        content="Who is Ahab?", timestamp=messages[0].parts[0].timestamp
    )
    assert isinstance(messages[1], ModelResponse)
    assert messages[1].parts == [TextPart(content="The captain.")]
    last = messages[-1]
    assert isinstance(last, ModelRequest)
    assert last.parts[-1].content == "Who is Ishmael?"


async def test_runs_a_tool_and_streams_the_answer_after_it():
    stream, calls = _streaming(
        {0: DeltaToolCall(name="read", json_args='{"ref": "b1"}', tool_call_id="t1")},
        ["He is ", "the narrator."],
    )
    deps = Library(books={"b1": "Call me Ishmael."}, asked=[])

    chunks, answer = await _answer(
        _chat(tools=[read], max_tool_calls=2), stream, context="Moby-Dick.", deps=deps
    )

    assert deps.asked == ["b1"]
    assert answer.text == "He is the narrator."
    second_request = calls[1][0][-1]
    returns = [p for p in second_request.parts if isinstance(p, ToolReturnPart)]
    assert returns[0].content == "Call me Ishmael."


async def test_hides_the_tools_once_the_cap_is_reached():
    stream, calls = _streaming(
        {0: DeltaToolCall(name="read", json_args='{"ref": "b1"}', tool_call_id="t1")},
        {0: DeltaToolCall(name="read", json_args='{"ref": "b2"}', tool_call_id="t2")},
        ["Done."],
    )
    deps = Library(books={"b1": "One.", "b2": "Two."}, asked=[])

    _, answer = await _answer(
        _chat(tools=[read], max_tool_calls=2), stream, context="Books.", deps=deps
    )

    tool_names = [[t.name for t in info.function_tools] for _, info in calls]
    assert tool_names == [["read"], ["read"], []]
    assert deps.asked == ["b1", "b2"]
    assert answer.text == "Done."


async def test_tools_stay_available_without_a_cap():
    stream, calls = _streaming(["Fine."])

    await _answer(_chat(tools=[read]), stream, context="Books.", deps=Library({}, []))

    assert [t.name for t in calls[0][1].function_tools] == ["read"]


async def test_an_error_before_the_first_chunk_raises():
    async def failing(messages, info) -> AsyncIterator[str]:
        raise ModelAPIError(model_name=HAIKU_MODEL, message="overloaded")
        yield ""  # pragma: no cover

    with pytest.raises(ModelAPIError):
        await _answer(_chat(), failing, context="Books.")


def test_caches_the_instructions_and_uses_the_model_and_effort():
    chat = _chat(effort="low")

    settings = chat.agent.model.settings

    assert chat.agent.model.model_name == HAIKU_MODEL
    assert settings["anthropic_cache_instructions"] is True
    assert settings["anthropic_effort"] == "low"
    assert settings["max_tokens"] == 16_000


def test_builds_its_agent_lazily_and_once(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    chat = _chat()  # no settings read yet

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic-key")
    assert chat.agent is chat.agent


@pytest.fixture
def test_endpoints(monkeypatch):
    monkeypatch.setenv("ENABLE_TEST_ENDPOINTS", "true")
    get_app_settings.cache_clear()
    yield
    get_app_settings.cache_clear()


async def test_streams_the_canned_answer_in_test_mode(test_endpoints):
    chat = _chat(canned_answer="Canned answer [a1].")

    async with chat.stream("Q?", context="Doc") as answer:
        chunks = [chunk async for chunk in answer]

    assert chunks == ["Canned", " answer", " [a1]."]
    assert answer.text == "Canned answer [a1]."
    assert answer.usage is not None
    assert chat.model_name == "canned"


def test_uses_claude_when_test_endpoints_are_off(monkeypatch):
    monkeypatch.delenv("ENABLE_TEST_ENDPOINTS", raising=False)
    get_app_settings.cache_clear()
    chat = _chat(canned_answer="Canned.")

    assert chat.canned is False
    assert chat.model_name == HAIKU_MODEL
    get_app_settings.cache_clear()


def test_a_chat_without_a_canned_answer_uses_claude_in_test_mode(test_endpoints):
    chat = _chat()

    assert chat.canned is False
    assert chat.model_name == HAIKU_MODEL
