"""Claude agents for the backend's LLM calls, built with `pydantic-ai`.

`HAIKU_MODEL` is the one cheap model every high-volume call uses (tagging,
update headlines, splitting stories into updates, story texts and breaking
news), so they all move to a new Haiku together.

Claude Haiku 5.5 thinks by default (adaptive, effort `medium`). Callers pick
an effort level: `low` for classification-style calls, where more thinking
adds cost and latency but not accuracy.

A refusal (`stop_reason: "refusal"`) raises `pydantic_ai.exceptions.ContentFilterError`
from `Agent.run`, like any other failed call; it never comes back as an
empty answer. Claude Haiku 5.5 has no server-side fallback.
"""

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
