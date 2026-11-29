"""Taxonomy: the vocabulary articles are described with -- tag categories,
tags, entities and regions (with alliance memberships).

Owned tables (only this domain writes them): `tag_categories`, `tags`,
`entities`, `regions`, `alliance_memberships`.

Taxonomy is the lowest domain: it imports only `api.platform`. The link tables
between news entries and these terms (`news_entry_tags`, `news_entry_entities`,
`news_entry_regions`) belong to news, and user preferences over them belong to
users. When removing a tag needs its news links gone, the caller passes that
step in (`remove_tag(..., unlink_tag=...)`).

Other code imports `api.domains.taxonomy.service.<module>` or
`api.domains.taxonomy.types`. `.crud` and `.rules` are private to the domain.
"""
