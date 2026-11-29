"""News: where articles come from and what they are -- news sources and feeds,
ingested entries, extracted article text, and each entry's tag, entities and
regions (set by the LLM tagger), plus the admin views over them (entry list,
feed stats, tagging health) and entity search ranked by coverage.

Owned tables (only this domain writes them): `news_sources`, `news_feeds`,
`news_entries`, `news_entry_tags`, `news_entry_entities`, `news_entry_regions`.

News imports only `api.domains.users`, `api.domains.taxonomy` and
`api.platform`. It reads `user_entity_preferences` (users) to attach a
reader's entity rules to entries. Story grouping, the ranked feed and Top
stories sit above it and are not imported here.

Other code imports `api.domains.news.service.<module>` or
`api.domains.news.types`. `.crud` and `.rules` are private to the domain.
"""
