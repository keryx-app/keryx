"""Technical building blocks shared by every domain: database sessions, settings,
logging, email sending, embeddings, Redis pub/sub, the Inngest client and the
RSS readers.

Nothing here knows about the product. `api.platform` must not import
`api.domains`, `api.routers` or `api.inngest` (enforced by import-linter, see
`backend/pyproject.toml`).
"""
