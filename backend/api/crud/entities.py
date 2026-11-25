import logging
import uuid
from collections import defaultdict

from pydantic import BaseModel
from sqlalchemy import and_, func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.news import Entity, news_entry_entities
from infrastructure.models.user import EntityRule, UserEntityPreference

logger = logging.getLogger(__name__)


class EntityItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    name: str


class EntryEntityItem(BaseModel):
    """An entity linked to a news entry, with the reader's rule for it
    (None when they set none)."""

    id: str
    name: str
    rule: EntityRule | None


class EntitySearchItem(BaseModel):
    """An entity matched by a name search, with how many news entries it is
    linked to."""

    id: str
    name: str
    article_count: int


async def select_entity_names_by_link_count(limit: int, db: AsyncSession) -> list[str]:
    """The `limit` entity names linked to the most news entries, most-linked
    first (ties broken by name). Fed to the LLM as a canonical vocabulary so
    it reuses an established spelling instead of inventing an alias. Entities
    with zero links are still included (they sort last) so a freshly-created
    entity is available to the very next classification run."""
    link_count = func.count(news_entry_entities.c.news_entry_id)
    stmt = (
        select(Entity.name)
        .outerjoin(news_entry_entities, news_entry_entities.c.entity_id == Entity.id)
        .group_by(Entity.id, Entity.name)
        .order_by(link_count.desc(), Entity.name.asc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    return [name for (name,) in result.all()]


def _escape_like(value: str) -> str:
    """Escapes LIKE's wildcards (and the escape character itself) so `value`
    matches literally. Postgres's default LIKE escape is a backslash."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


async def select_entities_by_name_prefix(
    prefix: str, limit: int, db: AsyncSession
) -> list[EntitySearchItem]:
    """Up to `limit` entities whose name starts with `prefix`, ignoring case,
    each with its count of linked news entries. Most-linked first, then by
    name (case-insensitively), then id. Entities with zero links are included
    and sort last.

    The match is `lower(name) LIKE lower('<prefix>%')`, which the
    `ix_entities_lower_name_pattern` (`text_pattern_ops`) index serves. The
    plain `uq_entities_lower_name` index can't, because the database
    collation isn't C."""
    # Postgres lowercases the pattern too, so it agrees with `lower(name)` on
    # non-ASCII input (Python's str.lower() differs, e.g. Greek final sigma).
    # Escaping first is safe: `\ % _` are ASCII and unaffected by lowering.
    pattern = func.lower(literal(f"{_escape_like(prefix)}%"))
    link_count = func.count(news_entry_entities.c.news_entry_id)
    stmt = (
        select(Entity.id, Entity.name, link_count.label("article_count"))
        .outerjoin(news_entry_entities, news_entry_entities.c.entity_id == Entity.id)
        .where(func.lower(Entity.name).like(pattern))
        .group_by(Entity.id, Entity.name)
        .order_by(link_count.desc(), func.lower(Entity.name), Entity.id)
        .limit(limit)
    )
    result = await db.execute(stmt)
    return [
        EntitySearchItem(id=id_, name=name, article_count=count)
        for id_, name, count in result.all()
    ]


async def select_entity_exists(entity_id: str, db: AsyncSession) -> bool:
    """Whether an entity with this id is stored."""
    stmt = select(select(Entity.id).where(Entity.id == entity_id).exists())
    return bool(await db.scalar(stmt))


async def select_entities_with_rules_for_entries(
    entry_ids: list[str], user_id: uuid.UUID, db: AsyncSession
) -> dict[str, list[EntryEntityItem]]:
    """Every entity linked to each of `entry_ids`, with `user_id`'s rule for
    it, in a single query -- so a feed page costs one round trip however many
    entries it holds. Keyed by news entry id; entries with no entities are
    absent. Each entry's entities are ordered by name (case-insensitively),
    then id."""
    if not entry_ids:
        return {}

    stmt = (
        select(
            news_entry_entities.c.news_entry_id,
            Entity.id,
            Entity.name,
            UserEntityPreference.rule,
        )
        .select_from(news_entry_entities)
        .join(Entity, Entity.id == news_entry_entities.c.entity_id)
        .outerjoin(
            UserEntityPreference,
            and_(
                UserEntityPreference.entity_id == Entity.id,
                UserEntityPreference.user_id == user_id,
            ),
        )
        .where(news_entry_entities.c.news_entry_id.in_(entry_ids))
        .order_by(
            news_entry_entities.c.news_entry_id, func.lower(Entity.name), Entity.id
        )
    )
    result = await db.execute(stmt)
    by_entry: dict[str, list[EntryEntityItem]] = defaultdict(list)
    for entry_id, entity_id, name, rule in result.all():
        by_entry[entry_id].append(EntryEntityItem(id=entity_id, name=name, rule=rule))
    return dict(by_entry)


def _dedupe_case_insensitively(names: list[str]) -> dict[str, str]:
    """{casefolded_key: first-seen original spelling}."""
    by_key: dict[str, str] = {}
    for name in names:
        by_key.setdefault(name.casefold(), name)
    return by_key


async def get_or_create_entities(names: list[str], db: AsyncSession) -> dict[str, str]:
    """Maps every distinct (case-insensitively) name in `names` to an
    `Entity.id`, creating rows that don't exist yet.

    Insert uses ON CONFLICT DO NOTHING against the `lower(name)` unique
    index so two concurrent classification runs extracting the same entity
    converge instead of one raising IntegrityError; the row is then read
    back in the follow-up SELECT regardless of which run created it.
    """
    if not names:
        return {}

    by_key = _dedupe_case_insensitively(names)
    keys = list(by_key)

    async def _load() -> dict[str, str]:
        rows = await db.execute(
            select(Entity.id, Entity.name).where(func.lower(Entity.name).in_(keys))
        )
        return {name.casefold(): id_ for id_, name in rows.all()}

    existing = await _load()
    missing = [by_key[k] for k in keys if k not in existing]
    if missing:
        await db.execute(
            insert(Entity)
            .values([{"name": name} for name in missing])
            .on_conflict_do_nothing()
        )
        await db.commit()
        existing = await _load()

    return {
        name: existing[name.casefold()]
        for name in dict.fromkeys(names)
        if name.casefold() in existing
    }


async def link_entities_to_news_entry(
    news_entry_id: str, entity_ids: list[str], db: AsyncSession
) -> None:
    """Links each of `entity_ids` to `news_entry_id`. Rows that already exist
    are left untouched (ON CONFLICT DO NOTHING) so an Inngest step retry
    re-running classification for the same entry converges rather than
    raising on the composite primary key."""
    if not entity_ids:
        return

    await db.execute(
        insert(news_entry_entities)
        .values(
            [
                {"news_entry_id": news_entry_id, "entity_id": entity_id}
                for entity_id in entity_ids
            ]
        )
        .on_conflict_do_nothing()
    )
    await db.commit()
