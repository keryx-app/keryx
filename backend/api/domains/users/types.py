"""Plain data types returned by the users domain. No ORM objects: crud maps
rows into these, and callers (routers, other domains) build on them."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from api.domains.taxonomy.types import RegionItem, TagWithCategoryItem
from infrastructure.models.subscription import Plan
from infrastructure.models.user import EntityRule, RegionPreference, TagPreference


class TagPreferenceItem(TagWithCategoryItem):
    preference: TagPreference


class RegionPreferenceItem(RegionItem):
    preference: RegionPreference


class EntityPreferenceItem(BaseModel):
    entity_id: str
    entity_name: str
    rule: EntityRule
    created_at: datetime
    updated_at: datetime


class SubscriptionItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: uuid.UUID
    plan: Plan
    created_at: datetime
    updated_at: datetime


class FeedSettingsItem(BaseModel):
    """The reader's Settings -> Feed choices."""

    hide_paywalled: bool
    include_breaking_news: bool


class FeedSettingsUpdateItem(BaseModel):
    settings: FeedSettingsItem
    # True when the change alters how the feed is scored, so the caller
    # must rebuild it.
    changes_ranking: bool
