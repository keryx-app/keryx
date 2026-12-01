from datetime import datetime
from typing import Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from infrastructure.models.news import RegionKind
from infrastructure.models.newsletter import NewsletterFrequency, Weekday
from infrastructure.models.user import EntityRule, RegionPreference, TagPreference


class TagPreferenceIn(BaseModel):
    tag_id: str
    preference: TagPreference


class TagPreferencesIn(BaseModel):
    preferences: list[TagPreferenceIn]


class TagCategoryOut(BaseModel):
    id: str
    name: str

    class Config:
        from_attributes = True


class TagOut(BaseModel):
    id: str
    title: str
    category: TagCategoryOut
    preference: TagPreference

    class Config:
        from_attributes = True


class TagsOut(BaseModel):
    tags: list[TagOut]


class RegionPreferenceIn(BaseModel):
    region_id: str
    preference: RegionPreference


class RegionPreferencesIn(BaseModel):
    preferences: list[RegionPreferenceIn]


class RegionOut(BaseModel):
    id: str
    name: str
    kind: RegionKind
    parent_id: str | None
    preference: RegionPreference

    class Config:
        from_attributes = True


class RegionsOut(BaseModel):
    regions: list[RegionOut]


class NewsletterPreferenceIn(BaseModel):
    frequency: NewsletterFrequency
    send_hour: int = Field(ge=0, le=23)
    weekday: Weekday | None = None
    timezone: str

    @field_validator("timezone")
    @classmethod
    def timezone_must_be_iana(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Unknown timezone: {value!r}") from exc
        return value

    @model_validator(mode="after")
    def weekday_only_for_weekly(self) -> Self:
        if self.frequency == NewsletterFrequency.WEEKLY and self.weekday is None:
            raise ValueError("weekday is required for a weekly newsletter")
        if self.frequency == NewsletterFrequency.DAILY and self.weekday is not None:
            raise ValueError("weekday must be omitted for a daily newsletter")
        return self


class NewsletterPreferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    frequency: NewsletterFrequency
    send_hour: int
    weekday: Weekday | None
    timezone: str
    next_send_at: datetime


class EntityRuleIn(BaseModel):
    rule: EntityRule


class EntityRefOut(BaseModel):
    id: str
    name: str


class EntityRuleOut(BaseModel):
    entity: EntityRefOut
    rule: EntityRule
    updated_at: datetime


class EntityRulesOut(BaseModel):
    entities: list[EntityRuleOut]


class SeenOut(BaseModel):
    previous_seen_at: datetime | None


class FeedSettingsIn(BaseModel):
    """Only the settings sent change; at least one is required."""

    hide_paywalled: bool | None = None
    include_breaking_news: bool | None = None

    @model_validator(mode="after")
    def at_least_one_setting(self) -> Self:
        if self.hide_paywalled is None and self.include_breaking_news is None:
            raise ValueError("Send at least one setting")
        return self


class FeedSettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    hide_paywalled: bool
    include_breaking_news: bool
