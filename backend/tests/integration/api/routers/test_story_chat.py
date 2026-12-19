"""Integration tests for `POST /stories/{story_id}/chat` (routers/chat). Real
ASGI app and Postgres. `ENABLE_TEST_ENDPOINTS` is on in integration tests,
so the chat streams its canned answer unless a test swaps the model."""

import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.models.function import FunctionModel
from sqlalchemy import select

from api.domains.chat.crud.messages import insert_chat_message
from api.domains.chat.service.story_chat import CANNED_ANSWER, story_chat
from api.domains.chat.types import ChatMessageRecord
from api.domains.stories.crud.updates import merge_stories
from api.main import app
from api.platform.llm import HAIKU_MODEL
from api.platform.settings import get_chat_settings
from infrastructure.models.chat import ChatMessage
from tests.integration.api.story_helpers import StoryWorld

QUESTION = {"messages": [{"role": "user", "content": "What was agreed?"}]}


@pytest.fixture(autouse=True)
def _fresh_chat():
    get_chat_settings.cache_clear()
    story_chat.cache_clear()
    yield
    story_chat.cache_clear()
    get_chat_settings.cache_clear()


@pytest.fixture
def world(db_session) -> StoryWorld:
    return StoryWorld(db_session)


@pytest.fixture
async def story(world) -> str:
    tag = await world.tag("Story Chat Energy")
    entry = await world.entry(tag, source="Reuters", title="Ministers agree a gas cap")
    return await world.group("Gas price cap", tag, [entry])


async def post_chat(story_id: str, body: dict) -> httpx.Response:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(f"/stories/{story_id}/chat", json=body)


def events_of(response: httpx.Response) -> list[tuple[str, dict]]:
    events = []
    for block in response.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.split("\n"))
        events.append((lines["event"], json.loads(lines["data"])))
    return events


def _failing_model(*chunks: str) -> FunctionModel:
    async def stream(messages, info) -> AsyncIterator[str]:
        for chunk in chunks:
            yield chunk
        raise ModelAPIError(model_name=HAIKU_MODEL, message="overloaded")

    return FunctionModel(stream_function=stream)


async def test_streams_a_cited_answer_and_logs_it(
    authenticated_user, story, db_session
):
    response = await post_chat(story, QUESTION)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = events_of(response)
    assert {name for name, _ in events[:-1]} == {"delta"}
    assert "".join(data["text"] for _, data in events[:-1]) == CANNED_ANSWER
    name, done = events[-1]
    assert name == "done"
    assert done["remaining_today"] == 29
    [citation] = done["citations"]
    assert citation["ref"] == "a1"
    assert citation["publisher"] == "Reuters"
    assert citation["title"] == "Ministers agree a gas cap"

    [row] = (await db_session.execute(select(ChatMessage))).scalars().all()
    assert row.user_id == authenticated_user.id
    assert row.story_id == story
    assert row.question == "What was agreed?"
    assert row.answer == CANNED_ANSWER
    assert row.cited_article_ids == [citation["article_id"]]
    assert row.model == "canned"


async def test_429_once_todays_questions_are_used(
    authenticated_user, story, db_session
):
    for _ in range(30):
        await insert_chat_message(
            ChatMessageRecord(
                user_id=authenticated_user.id,
                story_id=story,
                question="Q",
                answer="A",
                cited_article_ids=[],
                dropped_citations=0,
                model="canned",
                input_tokens=0,
                output_tokens=0,
                cache_read_tokens=0,
            ),
            db_session,
        )

    response = await post_chat(story, QUESTION)

    assert response.status_code == 429
    body = response.json()
    assert body["daily_limit"] == 30
    assert datetime.fromisoformat(body["resets_at"]) > datetime.now(UTC)


async def test_409_when_the_conversation_is_too_long(authenticated_user, story):
    messages = []
    for i in range(11):
        messages.append({"role": "user", "content": f"Question {i}"})
        messages.append({"role": "assistant", "content": f"Answer {i}"})

    response = await post_chat(story, {"messages": messages[:-1]})

    assert response.status_code == 409


async def test_404_for_a_merged_story(authenticated_user, world, story, db_session):
    tag = await world.tag("Story Chat Merge")
    survivor = await world.group("Survivor", tag, [await world.entry(tag)])
    await merge_stories(survivor, [story], db_session)
    await db_session.commit()

    response = await post_chat(story, QUESTION)

    assert response.status_code == 404


async def test_404_for_an_unknown_story(authenticated_user):
    response = await post_chat("no-such-story", QUESTION)

    assert response.status_code == 404


async def test_422_when_the_conversation_ends_with_an_answer(authenticated_user, story):
    body = {
        "messages": [
            {"role": "user", "content": "What was agreed?"},
            {"role": "assistant", "content": "A cap [a1]."},
        ]
    }

    response = await post_chat(story, body)

    assert response.status_code == 422


async def test_503_when_the_model_fails_before_answering(
    authenticated_user, story, db_session
):
    with story_chat().agent.override(model=_failing_model()):
        response = await post_chat(story, QUESTION)

    assert response.status_code == 503
    assert (await db_session.execute(select(ChatMessage))).scalars().all() == []


async def test_an_error_event_when_the_answer_breaks_off(
    authenticated_user, story, db_session
):
    with story_chat().agent.override(model=_failing_model("Ministers ")):
        response = await post_chat(story, QUESTION)

    assert response.status_code == 200
    assert events_of(response) == [
        ("delta", {"text": "Ministers "}),
        ("error", {"code": "cut_off", "message": "The answer was cut off. Try again."}),
    ]
    assert (await db_session.execute(select(ChatMessage))).scalars().all() == []


async def test_401_when_signed_out(story):
    response = await post_chat(story, QUESTION)

    assert response.status_code == 401
