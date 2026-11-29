"""Ranking: what each reader sees first -- the personalized news score, the
cached ranked feed, story importance and the shared Top stories candidate sets,
per-reader Top stories, and asking for texts for the stories readers will see.

Owned tables (only this domain writes them): `user_feed_items`,
`top_story_candidates`. Ranking reads and joins every lower domain's tables (the
ranked feed stays one query) but writes none of them.

Ranking imports `api.domains.engagement`, `stories`, `news`, `users`,
`taxonomy` (service modules and types) and `api.platform`.

Other code imports `api.domains.ranking.service.<module>` or
`api.domains.ranking.types`. `.crud` and `.rules` are private to the domain.
"""
