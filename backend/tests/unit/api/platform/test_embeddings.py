"""Unit tests for the Voyage AI embedding client (api/platform/embeddings.py).

The Voyage client is mocked throughout -- exercising it for real means
calling the live Voyage API, which unit tests must never do.
"""

from unittest.mock import AsyncMock, MagicMock, patch

from api.platform.embeddings import _EMBEDDING_MODEL, EmbeddingClient


def _voyage(embeddings=None) -> MagicMock:
    response = MagicMock()
    response.embeddings = embeddings
    voyage = MagicMock()
    voyage.embed = AsyncMock(return_value=response)
    return voyage


async def test_embed_returns_the_first_vector():
    voyage = _voyage([[0.1, 0.2, 0.3]])

    with patch.object(EmbeddingClient, "_client", voyage):
        result = await EmbeddingClient().embed("EU offers Canada associate membership")

    assert result == [0.1, 0.2, 0.3]
    voyage.embed.assert_awaited_once_with(
        ["EU offers Canada associate membership"], model=_EMBEDDING_MODEL
    )


async def test_embed_many_returns_one_vector_per_text_in_one_call():
    voyage = _voyage([[0.1, 0.2], [0.3, 0.4]])

    with patch.object(EmbeddingClient, "_client", voyage):
        result = await EmbeddingClient().embed_many(["first", "second"])

    assert result == [[0.1, 0.2], [0.3, 0.4]]
    voyage.embed.assert_awaited_once_with(["first", "second"], model=_EMBEDDING_MODEL)


async def test_embed_many_of_nothing_calls_nothing():
    voyage = _voyage()

    with patch.object(EmbeddingClient, "_client", voyage):
        assert await EmbeddingClient().embed_many([]) == []

    voyage.embed.assert_not_awaited()
