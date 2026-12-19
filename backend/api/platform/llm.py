"""Claude agents for the backend's LLM calls, built with `pydantic-ai`.

`HAIKU_MODEL` is the one cheap model every high-volume call uses (tagging,
update headlines, splitting stories into updates, story texts and breaking
news), so they all move to a new Haiku together.

Claude Haiku 5.5 thinks by default (adaptive, effort `medium`). Callers pick
an effort level: `low` for classification-style calls, where more thinking
adds cost and latency but not accuracy.

Each LLM call is an `LlmTask`: one instance per call, declared at module
level next to its prompt and output type. The task builds its agent on
first use, so importing a module never reads settings.

A conversation (a reader asking follow-up questions about one document) is
an `LlmChat` instead: plain-text answers streamed as they're written, tools
the model may call, and a prompt-cache point after the shared context.
While `AppSettings.enable_test_endpoints` is true, a chat with a
`canned_answer` streams that instead of calling Claude, so e2e runs need no
API key and cost nothing.

A refusal (`stop_reason: "refusal"`) raises `pydantic_ai.exceptions.ContentFilterError`
from `Agent.run`, like any other failed call; it never comes back as an
empty answer. Claude Haiku 5.5 has no server-side fallback.
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import cached_property
from typing import Literal

from pydantic_ai import (
    Agent,
    AgentRunResultEvent,
    AgentStreamEvent,
    ModelRequest,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    RunContext,
    TextPart,
    TextPartDelta,
    Tool,
    UserPromptPart,
)
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel, AnthropicModelSettings
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.tools import ToolDefinition

from api.platform.settings import get_anthropic_settings, get_app_settings

HAIKU_MODEL = "claude-haiku-5-5"

MAX_TOKENS = 16_000
"""Room for thinking plus the largest answer (a 25-article tagging batch).
Without it pydantic-ai sends the model's 128K maximum, which makes it
stream every call behind the scenes."""

Effort = Literal["low", "medium", "high"]


def build_model(
    model_name: str,
    *,
    effort: Effort | None = None,
    cache_instructions: bool = False,
) -> AnthropicModel:
    """The Anthropic model every agent here runs on. `effort` sets
    `output_config.effort`; leave it out to keep the model's default.
    `cache_instructions` puts a prompt-cache point after the instructions."""
    settings = get_anthropic_settings()
    model_settings = AnthropicModelSettings(max_tokens=MAX_TOKENS)
    if effort is not None:
        model_settings["anthropic_effort"] = effort
    if cache_instructions:
        model_settings["anthropic_cache_instructions"] = True
    return AnthropicModel(
        model_name,
        provider=AnthropicProvider(api_key=settings.anthropic_api_key),
        settings=model_settings,
    )


def build_agent(
    model_name: str, system_prompt: str, *, effort: Effort | None = None
) -> Agent:
    """An agent on `model_name` with `system_prompt`."""
    return Agent(
        model=build_model(model_name, effort=effort), system_prompt=system_prompt
    )


class LlmTask[OutputT]:
    """One kind of LLM call: a system prompt, the structured answer it
    returns, the model and the effort. Domains declare one instance per
    call and keep the prompt; this class holds no product knowledge."""

    def __init__(
        self,
        system_prompt: str,
        output_type: type[OutputT],
        *,
        model: str = HAIKU_MODEL,
        effort: Effort | None = None,
    ) -> None:
        self.system_prompt = system_prompt
        self.output_type = output_type
        self.model = model
        self.effort = effort

    @cached_property
    def agent(self) -> Agent:
        """Built on first use and then reused."""
        return build_agent(self.model, self.system_prompt, effort=self.effort)

    async def run(self, prompt: str, *, output_type: type | None = None) -> OutputT:
        """The answer to `prompt`. `output_type` overrides the task's own for
        calls whose answer shape is built per request (the tagging batch).
        Raises whatever `Agent.run` raises, a refusal included."""
        result = await self.agent.run(
            prompt, output_type=output_type or self.output_type
        )
        return result.output


@dataclass(frozen=True)
class ChatTurn:
    """One earlier turn of a conversation, as plain text."""

    role: Literal["user", "assistant"]
    text: str


@dataclass(frozen=True)
class ChatUsage:
    """Tokens one streamed answer used, over every request it took."""

    input_tokens: int
    output_tokens: int
    cache_read_tokens: int


class ChatStream:
    """One streamed answer. Iterate it for text chunks as they arrive;
    `text` holds everything streamed so far, and `usage` is set once the
    answer has ended.

    Text the model writes before calling a tool is streamed too, so `text`
    is always exactly what the reader saw."""

    def __init__(self, events: AsyncIterator[AgentStreamEvent | AgentRunResultEvent]):
        self._events = events
        self.text = ""
        self.usage: ChatUsage | None = None

    async def __aiter__(self) -> AsyncIterator[str]:
        async for event in self._events:
            chunk = _text_of(event)
            if chunk:
                self.text += chunk
                yield chunk
            elif isinstance(event, AgentRunResultEvent):
                usage = event.result.usage
                self.usage = ChatUsage(
                    input_tokens=usage.input_tokens,
                    output_tokens=usage.output_tokens,
                    cache_read_tokens=usage.cache_read_tokens,
                )


def _text_of(event: object) -> str:
    """The new text an event carries, if any."""
    if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
        return event.part.content
    if isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
        return event.delta.content_delta
    return ""


class LlmChat[DepsT]:
    """One kind of conversational LLM call: fixed instructions, the tools
    the model may call and the model and effort. Each answer is streamed as
    plain text. Domains declare one instance and keep the instructions;
    this class holds no product knowledge.

    `context` (a large block shared by many questions, such as a document
    being discussed) is sent after the instructions, and a prompt-cache
    point after it makes follow-up questions on the same context cheap.

    `model_name` is the model answers come from: `self.model`, or
    `"canned"` in test mode.

    Tools take a `RunContext[DepsT]` first. Once `max_tool_calls` tool
    calls have run, the tools are no longer offered, so the model has to
    answer with what it has instead of the run failing."""

    def __init__(
        self,
        instructions: str,
        *,
        tools: Sequence[Callable[..., Awaitable[str]]] = (),
        max_tool_calls: int | None = None,
        model: str = HAIKU_MODEL,
        effort: Effort | None = None,
        canned_answer: str | None = None,
    ) -> None:
        self.instructions = instructions
        self.tools = tuple(tools)
        self.max_tool_calls = max_tool_calls
        self.model = model
        self.effort = effort
        self.canned_answer = canned_answer

    @cached_property
    def canned(self) -> bool:
        """Whether answers are `canned_answer` (test mode, see the module
        docstring) rather than Claude's."""
        return (
            self.canned_answer is not None and get_app_settings().enable_test_endpoints
        )

    def _build_model(self) -> Model:
        if not self.canned:
            return build_model(self.model, effort=self.effort, cache_instructions=True)
        words = (self.canned_answer or "").split(" ")

        async def stream(_: list[ModelMessage], __: AgentInfo) -> AsyncIterator[str]:
            for i, word in enumerate(words):
                yield word if i == 0 else f" {word}"

        return FunctionModel(stream_function=stream, model_name="canned")

    @cached_property
    def agent(self) -> Agent[DepsT, str]:
        """Built on first use and then reused."""
        return Agent(
            model=self._build_model(),
            instructions=self.instructions,
            tools=[
                Tool(fn, takes_ctx=True, prepare=self._within_cap) for fn in self.tools
            ],
        )

    @property
    def model_name(self) -> str:
        return "canned" if self.canned else self.model

    async def _within_cap(
        self, ctx: RunContext[DepsT], tool: ToolDefinition
    ) -> ToolDefinition | None:
        if (
            self.max_tool_calls is not None
            and ctx.usage.tool_calls >= self.max_tool_calls
        ):
            return None
        return tool

    @asynccontextmanager
    async def stream(
        self,
        prompt: str,
        *,
        context: str,
        history: Sequence[ChatTurn] = (),
        deps: DepsT | None = None,
    ) -> AsyncIterator[ChatStream]:
        """Stream the answer to `prompt`, after the earlier turns in
        `history`. Raises whatever the model raises (a refusal, an API
        error) while it is iterated, before or after the first chunk."""
        async with self.agent.run_stream_events(
            prompt,
            instructions=context,
            message_history=[_message(turn) for turn in history],
            deps=deps,
        ) as events:
            yield ChatStream(events)


def _message(turn: ChatTurn) -> ModelMessage:
    if turn.role == "user":
        return ModelRequest(parts=[UserPromptPart(content=turn.text)])
    return ModelResponse(parts=[TextPart(content=turn.text)])
