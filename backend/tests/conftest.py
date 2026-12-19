"""Fixtures shared by unit and integration tests."""

import pytest

from api.platform.email import get_email_sender
from api.platform.embeddings import get_embedding_client
from tests.fakes import (
    FakeEmailSender,
    FakeEmbeddingClient,
    use_email_sender,
    use_embedding_client,
)


@pytest.fixture(autouse=True)
def _fresh_platform_clients():
    """Every test starts and ends with no cached email sender or embedding
    client, so a fake swapped in by one test never leaks into the next."""
    get_email_sender.cache_clear()
    get_embedding_client.cache_clear()
    yield
    get_email_sender.cache_clear()
    get_embedding_client.cache_clear()


@pytest.fixture
def fake_email_sender():
    with use_email_sender(FakeEmailSender()) as sender:
        yield sender


@pytest.fixture
def fake_embedding_client():
    with use_embedding_client(FakeEmbeddingClient()) as client:
        yield client
