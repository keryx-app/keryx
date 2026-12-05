"""Unit tests for the Voyage AI embedding wrapper (api/platform/embeddings.py).

The Voyage client is mocked throughout -- exercising it for real means
calling the live Voyage API, which unit tests must never do.
"""

from unittest.mock import AsyncMock, MagicMock, patch

from api.platform.embeddings import (
    _EMBEDDING_MODEL,
    generate_embedding,
    generate_embeddings,
)


async def test_generate_embedding_returns_the_first_vector():
    fake_response = MagicMock()
    fake_response.embeddings = [[0.1, 0.2, 0.3]]
    fake_client = MagicMock()
    fake_client.embed = AsyncMock(return_value=fake_response)

    with patch("api.platform.embeddings._get_client", return_value=fake_client):
        result = await generate_embedding("EU offers Canada associate membership")

    assert result == [0.1, 0.2, 0.3]
    fake_client.embed.assert_awaited_once_with(
        ["EU offers Canada associate membership"], model=_EMBEDDING_MODEL
    )


async def test_generate_embeddings_returns_one_vector_per_text_in_one_call():
    fake_response = MagicMock()
    fake_response.embeddings = [[0.1, 0.2], [0.3, 0.4]]
    fake_client = MagicMock()
    fake_client.embed = AsyncMock(return_value=fake_response)

    with patch("api.platform.embeddings._get_client", return_value=fake_client):
        result = await generate_embeddings(["first", "second"])

    assert result == [[0.1, 0.2], [0.3, 0.4]]
    fake_client.embed.assert_awaited_once_with(
        ["first", "second"], model=_EMBEDDING_MODEL
    )


async def test_generate_embeddings_of_nothing_calls_nothing():
    fake_client = MagicMock()
    fake_client.embed = AsyncMock()

    with patch("api.platform.embeddings._get_client", return_value=fake_client):
        assert await generate_embeddings([]) == []

    fake_client.embed.assert_not_awaited()
