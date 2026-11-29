"""Users: readers, their subscription, and their preferences over the taxonomy
-- tag preferences, region preferences and entity rules -- plus onboarding and
last-seen stamps.

Owned tables (only this domain writes them): `users`, `access_tokens` (through
fastapi-users in `api/auth.py`), `subscriptions`, `selected_tags`,
`selected_regions`, `user_entity_preferences`.

Users imports only `api.domains.taxonomy` and `api.platform`. Changing a
preference doesn't rebuild the reader's feed here: the router calls the
feed refresh after the users call, since users can't import news.

Import from here or from `api.domains.users.types`, never from `.service` or
`.crud`.
"""

from api.domains.users.service.entity_preferences import (
    UnknownEntityError,
    clear_entity_rule,
    list_entity_rules,
    set_entity_rule,
)
from api.domains.users.service.region_preferences import (
    DuplicateRegionIdsError,
    UnknownRegionsError,
    list_region_preferences,
    set_region_preferences,
)
from api.domains.users.service.subscriptions import (
    PlanLimits,
    register_free_subscription,
)
from api.domains.users.service.users import (
    DuplicateTagIdsError,
    UnknownTagsError,
    complete_onboarding,
    list_active_user_ids,
    list_tag_preferences,
    mark_news_seen,
    set_tag_preferences,
)
from api.domains.users.types import (
    EntityPreferenceItem,
    RegionPreferenceItem,
    SubscriptionItem,
    TagPreferenceItem,
)

__all__ = [
    "DuplicateRegionIdsError",
    "DuplicateTagIdsError",
    "EntityPreferenceItem",
    "PlanLimits",
    "RegionPreferenceItem",
    "SubscriptionItem",
    "TagPreferenceItem",
    "UnknownEntityError",
    "UnknownRegionsError",
    "UnknownTagsError",
    "clear_entity_rule",
    "complete_onboarding",
    "list_active_user_ids",
    "list_entity_rules",
    "list_region_preferences",
    "list_tag_preferences",
    "mark_news_seen",
    "register_free_subscription",
    "set_entity_rule",
    "set_region_preferences",
    "set_tag_preferences",
]
