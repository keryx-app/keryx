"""Voyage AI embedding generation for similarity-based news grouping.

Called from `api.domains.stories.service.grouping` -- one embedding per CLASSIFIED news
entry, compared by cosine similarity with the recent articles of every tag
(`api.domains.stories.service.grouping.CandidatePool`).
"""

from functools import lru_cache

import voyageai

from api.platform.settings import get_voyage_settings

_EMBEDDING_MODEL = "voyage-3.5"


@lru_cache
def _get_client() -> voyageai.AsyncClient:
    settings = get_voyage_settings()
    return voyageai.AsyncClient(api_key=settings.voyage_api_key)


async def generate_embedding(text: str) -> list[float]:
    """Returns the embedding vector for `text`, via a single-item Voyage
    `embed` call."""
    result = await _get_client().embed([text], model=_EMBEDDING_MODEL)
    return result.embeddings[0]


async def generate_embeddings(texts: list[str]) -> list[list[float]]:
    """Returns one embedding per text, in order, from a single Voyage `embed`
    call. Callers keep batches well under Voyage's per-request limits (1,000
    texts, 320K tokens for voyage-3.5)."""
    if not texts:
        return []
    result = await _get_client().embed(texts, model=_EMBEDDING_MODEL)
    return result.embeddings
