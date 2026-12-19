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

A refusal (`stop_reason: "refusal"`) raises `pydantic_ai.exceptions.ContentFilterError`
from `Agent.run`, like any other failed call; it never comes back as an
empty answer. Claude Haiku 5.5 has no server-side fallback.
"""

from functools import cached_property
from typing import Literal

from pydantic_ai import Agent
from pydantic_ai.models.anthropic import AnthropicModel, AnthropicModelSettings
from pydantic_ai.providers.anthropic import AnthropicProvider

from api.platform.settings import get_anthropic_settings

HAIKU_MODEL = "claude-haiku-5-5"

MAX_TOKENS = 16_000
"""Room for thinking plus the largest answer (a 25-article tagging batch).
Without it pydantic-ai sends the model's 128K maximum, which makes it
stream every call behind the scenes."""

Effort = Literal["low", "medium", "high"]


def build_agent(
    model_name: str, system_prompt: str, *, effort: Effort | None = None
) -> Agent:
    """An agent on `model_name` with `system_prompt`. `effort` sets
    `output_config.effort`; leave it out to keep the model's default."""
    settings = get_anthropic_settings()
    model_settings = AnthropicModelSettings(max_tokens=MAX_TOKENS)
    if effort is not None:
        model_settings["anthropic_effort"] = effort
    model = AnthropicModel(
        model_name,
        provider=AnthropicProvider(api_key=settings.anthropic_api_key),
        settings=model_settings,
    )
    return Agent(model=model, system_prompt=system_prompt)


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
