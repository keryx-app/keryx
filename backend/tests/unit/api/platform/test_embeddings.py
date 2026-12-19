"""Unit tests for the Voyage AI embedding client (api/platform/embeddings.py).

The Voyage client is mocked throughout -- exercising it for real means
calling the live Voyage API, which unit tests must never do.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from api.platform.embeddings import (
    _EMBEDDING_MODEL,
    EmbeddingClient,
    cosine_similarity,
    unit_vector,
)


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


def test_unit_vector_scales_to_length_one():
    vector = unit_vector([3.0, 4.0])

    assert vector.dtype == np.float32
    assert vector.tolist() == pytest.approx([0.6, 0.8])


def test_unit_vector_of_the_zero_vector_is_none():
    assert unit_vector([0.0, 0.0]) is None


def test_cosine_similarity_compares_directions_not_lengths():
    assert cosine_similarity([1.0, 0.0], [5.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [0.0, 2.0]) == pytest.approx(0.0)
    assert cosine_similarity([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)


def test_cosine_similarity_with_a_zero_vector_is_zero():
    assert cosine_similarity([0.0, 0.0], [1.0, 2.0]) == 0.0
