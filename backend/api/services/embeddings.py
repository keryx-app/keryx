"""Voyage AI embedding generation for similarity-based news grouping.

Called from `api.services.grouping` -- one embedding per CLASSIFIED news
entry, used for cosine-similarity comparison against same-tag/recent-window
candidates. See docs/superpowers/specs/2026-09-16-news-grouping-design.md.
"""

from functools import lru_cache

import voyageai

from api.settings import get_voyage_settings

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
