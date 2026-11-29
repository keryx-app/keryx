"""Retry helpers shared by the Inngest functions' per-entry steps."""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence

logger = logging.getLogger(__name__)


_ATTEMPTS_PER_ENTRY = 3


async def attempt_entry(work: Callable[[], Awaitable[None]], label: str) -> bool:
    """Runs `work` up to `_ATTEMPTS_PER_ENTRY` times with a short backoff.
    Returns whether it succeeded; a final failure is logged, not raised, so
    one bad entry never re-runs the rest of its step."""
    for attempt in range(1, _ATTEMPTS_PER_ENTRY + 1):
        try:
            await work()
            return True
        except Exception:
            if attempt == _ATTEMPTS_PER_ENTRY:
                logger.exception("Giving up on %s after %d attempts", label, attempt)
                return False
            await asyncio.sleep(2**attempt)
    return False


def raise_if_all_failed(succeeded: Sequence[bool], action: str) -> None:
    """When every entry in a step failed, the cause is likely shared (the
    database, Voyage AI or Claude being down), so let Inngest retry the
    whole step later instead of moving on."""
    if succeeded and not any(succeeded):
        raise RuntimeError(f"Every entry in this step failed to {action}")
