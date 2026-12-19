"""Unit tests for the session helpers in api/inngest/functions/steps.py."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from api.inngest.functions.steps import in_session, run_in_session


class _Session:
    """An `async with SessionLocal() as db` stand-in that records closing."""

    def __init__(self) -> None:
        self.closed = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        self.closed = True


async def test_in_session_passes_the_session_last_and_returns_the_result():
    session = _Session()
    work = AsyncMock(return_value="done")

    with patch("api.inngest.functions.steps.SessionLocal", lambda: session):
        result = await in_session(work, "a", "b", pool="p")

    assert result == "done"
    work.assert_awaited_once_with("a", "b", session, pool="p")
    assert session.closed


async def test_run_in_session_runs_the_work_as_the_named_step():
    ran: list[str] = []

    async def run(step_id, handler):
        ran.append(step_id)
        return await handler()

    ctx = SimpleNamespace(step=SimpleNamespace(run=run))
    work = AsyncMock(return_value=["s-1"])

    with patch("api.inngest.functions.steps.SessionLocal", _Session):
        result = await run_in_session(ctx, "find-stories", work, "x")

    assert result == ["s-1"]
    assert ran == ["find-stories"]
    assert work.await_args.args[0] == "x"
