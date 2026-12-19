"""Unit tests for `api.platform.llm`."""

import json
from functools import partial

import httpx2
import pytest
from pydantic import BaseModel
from pydantic_ai.exceptions import ContentFilterError
from pydantic_ai.providers.anthropic import AnthropicProvider

from api.platform import llm
from api.platform.llm import HAIKU_MODEL, LlmTask, build_agent


class Verdict(BaseModel):
    breaking: bool


@pytest.fixture(autouse=True)
def _api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic-key")


def _fake_api(monkeypatch, response: dict) -> list[dict]:
    """Answers every Messages request with `response` and returns the
    request bodies sent."""
    sent: list[dict] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return httpx2.Response(200, json=response)

    client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    monkeypatch.setattr(
        llm, "AnthropicProvider", partial(AnthropicProvider, http_client=client)
    )
    return sent


def _message(content: list[dict], stop_reason: str, **extra) -> dict:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": HAIKU_MODEL,
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 5},
        **extra,
    }


def test_haiku_model_is_haiku_5_5():
    assert HAIKU_MODEL == "claude-haiku-5-5"


async def test_build_agent_sends_the_model_and_effort(monkeypatch):
    sent = _fake_api(
        monkeypatch,
        _message([{"type": "text", "text": '{"breaking": true}'}], "end_turn"),
    )
    agent = build_agent(HAIKU_MODEL, "Judge it.", effort="low")

    result = await agent.run("An earthquake", output_type=Verdict)

    assert result.output == Verdict(breaking=True)
    assert sent[0]["model"] == "claude-haiku-5-5"
    assert sent[0]["output_config"]["effort"] == "low"
    assert sent[0]["max_tokens"] == 16_000


async def test_build_agent_without_effort_keeps_the_model_default(monkeypatch):
    sent = _fake_api(
        monkeypatch,
        _message([{"type": "text", "text": '{"breaking": false}'}], "end_turn"),
    )
    agent = build_agent(HAIKU_MODEL, "Judge it.")

    await agent.run("A match report", output_type=Verdict)

    assert "effort" not in sent[0].get("output_config", {})


async def test_a_refusal_raises_instead_of_returning_an_empty_answer(monkeypatch):
    _fake_api(
        monkeypatch,
        _message(
            [],
            "refusal",
            stop_details={
                "type": "refusal",
                "category": "general_harms",
                "explanation": "Declined.",
            },
        ),
    )
    agent = build_agent(HAIKU_MODEL, "Judge it.", effort="low")

    with pytest.raises(ContentFilterError):
        await agent.run("Something declined", output_type=Verdict)


def test_llm_task_builds_its_agent_lazily_and_once(monkeypatch):
    built: list[tuple] = []

    def fake_build_agent(model, system_prompt, *, effort=None):
        built.append((model, system_prompt, effort))
        return object()

    monkeypatch.setattr(llm, "build_agent", fake_build_agent)
    task = LlmTask("Judge it.", Verdict, effort="low")

    assert built == []
    assert task.agent is task.agent
    assert built == [(HAIKU_MODEL, "Judge it.", "low")]


async def test_llm_task_run_returns_the_structured_answer(monkeypatch):
    sent = _fake_api(
        monkeypatch,
        _message([{"type": "text", "text": '{"breaking": true}'}], "end_turn"),
    )
    task = LlmTask("Judge it.", Verdict, effort="low")

    assert await task.run("An earthquake") == Verdict(breaking=True)
    assert sent[0]["model"] == "claude-haiku-5-5"
    assert sent[0]["output_config"]["effort"] == "low"


async def test_llm_task_run_can_override_the_output_type(monkeypatch):
    class Other(BaseModel):
        label: str

    _fake_api(
        monkeypatch,
        _message([{"type": "text", "text": '{"label": "keep"}'}], "end_turn"),
    )
    task = LlmTask("Judge it.", Verdict, model="claude-sonnet-5")

    assert await task.run("Anything", output_type=Other) == Other(label="keep")
