"""Voyage AI embedding generation for similarity-based news grouping.

Callers get the client from `get_embedding_client()`: `embed` for one text
(`api.domains.stories.service.grouping`, one embedding per CLASSIFIED news
entry, compared by cosine similarity with the recent articles of every tag)
and `embed_many` for a batch (`api.domains.stories.service.rematch`). Tests
swap the client in one place (`tests/fakes.py`).

`unit_vector` and `cosine_similarity` are the vector maths every caller that
compares embeddings shares (story grouping, story splitting, story chat).
"""

from functools import cached_property, lru_cache

import numpy as np
import voyageai

from api.platform.settings import get_voyage_settings

_EMBEDDING_MODEL = "voyage-3.5"


class EmbeddingClient:
    """Turns texts into embedding vectors with one Voyage `embed` call."""

    def __init__(self, model: str = _EMBEDDING_MODEL) -> None:
        self.model = model

    @cached_property
    def _client(self) -> voyageai.AsyncClient:
        return voyageai.AsyncClient(api_key=get_voyage_settings().voyage_api_key)

    async def embed(self, text: str) -> list[float]:
        """The embedding vector for `text`."""
        result = await self._client.embed([text], model=self.model)
        return result.embeddings[0]

    async def embed_many(self, texts: list[str]) -> list[list[float]]:
        """One embedding per text, in order, from a single call. Callers keep
        batches well under Voyage's per-request limits (1,000 texts, 320K
        tokens for voyage-3.5)."""
        if not texts:
            return []
        result = await self._client.embed(texts, model=self.model)
        return result.embeddings


def _build_client() -> EmbeddingClient:
    return EmbeddingClient()


@lru_cache
def get_embedding_client() -> EmbeddingClient:
    """The app's one embedding client, built on first use."""
    return _build_client()


def unit_vector(embedding: list[float]) -> np.ndarray | None:
    """`embedding` scaled to length 1, as float32, so a dot product of two
    unit vectors is their cosine similarity. `None` for the zero vector,
    which has no direction to compare."""
    vector = np.asarray(embedding, dtype=np.float32)
    norm = float(np.linalg.norm(vector))
    if norm == 0.0:
        return None
    return vector / norm


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """The cosine similarity of two embeddings, from -1 to 1; 0 when either
    is the zero vector."""
    unit_a, unit_b = unit_vector(a), unit_vector(b)
    if unit_a is None or unit_b is None:
        return 0.0
    return float(unit_a @ unit_b)
