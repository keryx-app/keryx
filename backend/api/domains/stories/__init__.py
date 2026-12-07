"""Stories: grouping articles into stories and their updates, the update
headlines and summaries, story TLDRs, which updates are breaking news, story
markers, the story page, and readers' saved stories.

Owned tables (only this domain writes them): `stories`, `story_updates`,
`story_bookmarks`, plus two columns of `news_entries` (owned by news) that are
grouping state: `story_update_id` and `embedding`. Story bookmarks live here,
not in engagement, because merging stories re-points them in the same
transaction (their foreign key cascades on delete).

Stories imports only `api.domains.news`, `api.domains.users`,
`api.domains.taxonomy` and `api.platform`. When it needs something from a
higher domain (a reader's news bookmarks on the story page) the caller passes
it in (`get_story_page(..., bookmarked_entry_ids=...)`). Ranking (which
updates are top, the reader's score) sits above it.

Other code imports `api.domains.stories.service.<module>` or
`api.domains.stories.types`. `.crud` and `.rules` are private to the domain.
"""
