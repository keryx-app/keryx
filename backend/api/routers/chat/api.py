"""Story chat (KER-305): `POST /stories/{story_id}/chat` streams a cited
answer to the reader's latest question as server-sent events.

Everything that can refuse the question happens before the response
starts, so it comes back as a plain status code through the domain error
handler: 404 (missing or merged story), 409 (conversation too long), 422 (no
question last), 429 (daily cap, with `resets_at`) and 503 (the model failed
before writing anything). Once streaming, a failure ends the stream with an
`error` event instead.
"""

from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_current_user
from api.domains.chat.service.errors import ChatCutOff
from api.domains.chat.service.story_chat import answer_story_question
from api.domains.chat.types import ChatDelta, ChatDone
from api.platform.database import SessionLocal, get_db
from api.platform.llm import ChatTurn
from api.platform.pubsub import EventStreamResponse, sse_event
from api.routers.chat.schemas import (
    StoryChatDeltaOut,
    StoryChatDoneOut,
    StoryChatErrorOut,
    StoryChatEventsOut,
    StoryChatEventType,
    StoryChatIn,
)
from infrastructure.models.user import User

router = APIRouter()


def _event(event: ChatDelta | ChatDone) -> str:
    if isinstance(event, ChatDelta):
        out = StoryChatDeltaOut(text=event.text)
        return sse_event(StoryChatEventType.DELTA, out.model_dump_json())
    done = StoryChatDoneOut.model_validate(event.model_dump())
    return sse_event(StoryChatEventType.DONE, done.model_dump_json())


async def _stream(
    first: ChatDelta | ChatDone, rest: AsyncIterator[ChatDelta | ChatDone]
) -> AsyncIterator[str]:
    yield _event(first)
    try:
        async for event in rest:
            yield _event(event)
    except ChatCutOff as exc:
        error = StoryChatErrorOut(code="cut_off", message=str(exc))
        yield sse_event(StoryChatEventType.ERROR, error.model_dump_json())


@router.post(
    "/{story_id}/chat",
    operation_id="createStoryChatAnswer",
    response_class=EventStreamResponse,
    responses={
        200: {
            "description": "Server-sent events: `delta`s, then `done` or `error`.",
            "model": StoryChatEventsOut,
        },
        429: {
            "description": "Today's questions are used up. The JSON body has "
            "`detail`, `daily_limit` and `resets_at`."
        },
    },
)
async def create_story_chat_answer(
    story_id: str,
    body: StoryChatIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conversation = [ChatTurn(role=m.role, text=m.content) for m in body.messages]
    answer = await answer_story_question(
        user.id, story_id, conversation, db, sessions=SessionLocal
    )
    events = aiter(answer)
    # Pulled before responding, so a model that fails straight away is a 503.
    first = await anext(events)
    return EventStreamResponse(_stream(first, events))
