"""Fakes for the platform's external clients, and the one place tests swap
them in. Each fake's methods are `AsyncMock`s, so tests assert on them the
usual way (`fake.send.assert_awaited_once()`)."""

from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import AsyncMock, patch

from api.platform.email import get_email_sender
from api.platform.embeddings import get_embedding_client


class FakeEmailSender:
    def __init__(self, resend_id: str | None = "re_fake") -> None:
        self.send = AsyncMock(return_value=resend_id)


class FakeEmbeddingClient:
    def __init__(self, vector: list[float] | None = None) -> None:
        self.embed = AsyncMock(return_value=vector or [1.0, 0.0])
        self.embed_many = AsyncMock(return_value=[])


@contextmanager
def use_email_sender(sender: FakeEmailSender) -> Iterator[FakeEmailSender]:
    """Makes `get_email_sender()` return `sender` everywhere."""
    get_email_sender.cache_clear()
    with patch("api.platform.email._build_sender", return_value=sender):
        yield sender
    get_email_sender.cache_clear()


@contextmanager
def use_embedding_client(
    client: FakeEmbeddingClient,
) -> Iterator[FakeEmbeddingClient]:
    """Makes `get_embedding_client()` return `client` everywhere."""
    get_embedding_client.cache_clear()
    with patch("api.platform.embeddings._build_client", return_value=client):
        yield client
    get_embedding_client.cache_clear()
