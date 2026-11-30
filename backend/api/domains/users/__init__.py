"""Users: readers, their subscription, and their preferences over the taxonomy
-- tag preferences, region preferences and entity rules -- their feed settings
(Hide paywalled), plus onboarding and last-seen stamps.

Owned tables (only this domain writes them): `users`, `access_tokens` (through
fastapi-users in `api/auth.py`), `subscriptions`, `selected_tags`,
`selected_regions`, `user_entity_preferences`.

Users imports only `api.domains.taxonomy` and `api.platform`. Changing a
preference doesn't rebuild the reader's feed here: the router calls the
feed refresh after the users call, since users can't import news.

Other code imports `api.domains.users.service.<module>` or
`api.domains.users.types`. `.crud` and `.rules` are private to the domain.
"""
