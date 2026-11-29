"""Engagement: what readers do with articles -- news bookmarks, reader events
(article opens, story expands) and the entity interests learned from them.

Owned tables (only this domain writes them): `bookmarks`, `reader_events`,
`user_entity_signals`. Story bookmarks belong to stories (merges re-point them
in the same transaction).

Engagement imports only lower domains (`stories`, `news`, `users`,
`taxonomy`) through their public APIs, and `api.platform`.

Other code imports `api.domains.engagement.service.<module>` or
`api.domains.engagement.types`. `.crud` and `.rules` are private to the domain.
"""
