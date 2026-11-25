"""Integration tests for `api/crud/entities.py` and the case-insensitive
uniqueness of `entities.name`.

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so the `lower(name)` unique index from
migration `6152733c8130` -- and the real ON CONFLICT / GROUP BY behaviour of
the crud functions -- is exercised for real rather than assumed via a mock.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from api.crud.entities import (
    EntitySearchItem,
    EntryEntityItem,
    get_or_create_entities,
    link_entities_to_news_entry,
    select_entities_by_name_prefix,
    select_entities_with_rules_for_entries,
    select_entity_exists,
    select_entity_names_by_link_count,
)
from api.crud.entity_preferences import upsert_entity_preference
from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
)
from infrastructure.models.news import (
    Entity,
    FeedType,
    NewsEntryModel,
    news_entry_entities,
)
from infrastructure.models.user import EntityRule, User


@pytest.fixture
async def feed_id(db_session) -> str:
    news_source = await insert_news_source("Test Source", False, db_session)
    source = await insert_news_feed(
        "Reuters",
        "https://example.com/reuters.xml",
        FeedType.RSS,
        news_source.id,
        db_session,
    )
    return source.id


async def _make_news_entry(db_session, feed_id: str, external_id: str) -> str:
    """Persists one news entry and returns its id -- Task 2's tests link
    entities to it."""
    await insert_news_entries(
        [
            NewsItem(
                title="A News Title",
                link=f"https://example.com/{external_id}",
                pub_date=datetime(2024, 1, 1, tzinfo=UTC),
                external_id=external_id,
            )
        ],
        feed_id,
        db_session,
    )
    result = await db_session.execute(
        select(NewsEntryModel.id).where(NewsEntryModel.external_id == external_id)
    )
    return result.scalar_one()


async def test_entities_name_is_case_insensitively_unique(db_session):
    db_session.add(Entity(name="Manchester United"))
    await db_session.commit()

    db_session.add(Entity(name="manchester united"))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_get_or_create_entities_creates_missing_rows(db_session):
    result = await get_or_create_entities(["Formula 1", "Kimi Antonelli"], db_session)

    assert set(result) == {"Formula 1", "Kimi Antonelli"}
    names = (
        (await db_session.execute(select(Entity.name).order_by(Entity.name)))
        .scalars()
        .all()
    )
    assert names == ["Formula 1", "Kimi Antonelli"]


async def test_get_or_create_entities_reuses_existing_row_case_insensitively(
    db_session,
):
    existing = Entity(name="Manchester United")
    db_session.add(existing)
    await db_session.commit()

    result = await get_or_create_entities(["manchester united"], db_session)

    assert result == {"manchester united": existing.id}
    count = (
        await db_session.execute(select(func.count()).select_from(Entity))
    ).scalar_one()
    assert count == 1


async def test_get_or_create_entities_dedupes_input_case_insensitively(db_session):
    result = await get_or_create_entities(["NATO", "nato"], db_session)

    assert len(result) == 2  # both input spellings map...
    assert len(set(result.values())) == 1  # ...to the same single row
    count = (
        await db_session.execute(select(func.count()).select_from(Entity))
    ).scalar_one()
    assert count == 1


async def test_get_or_create_entities_returns_empty_for_empty_input(db_session):
    assert await get_or_create_entities([], db_session) == {}


async def test_link_entities_to_news_entry_is_idempotent(db_session, feed_id):
    entry_id = await _make_news_entry(db_session, feed_id, "ext-link-1")
    ids = list(
        (await get_or_create_entities(["Greenland", "Denmark"], db_session)).values()
    )

    await link_entities_to_news_entry(entry_id, ids, db_session)
    await link_entities_to_news_entry(entry_id, ids, db_session)

    count = (
        await db_session.execute(
            select(func.count())
            .select_from(news_entry_entities)
            .where(news_entry_entities.c.news_entry_id == entry_id)
        )
    ).scalar_one()
    assert count == 2


async def test_select_entity_names_by_link_count_orders_by_link_count(
    db_session, feed_id
):
    entry_a = await _make_news_entry(db_session, feed_id, "ext-a")
    entry_b = await _make_news_entry(db_session, feed_id, "ext-b")
    ids = await get_or_create_entities(["Popular", "Middling", "Lonely"], db_session)

    await link_entities_to_news_entry(
        entry_a, [ids["Popular"], ids["Middling"]], db_session
    )
    await link_entities_to_news_entry(entry_b, [ids["Popular"]], db_session)

    names = await select_entity_names_by_link_count(10, db_session)
    assert names == ["Popular", "Middling", "Lonely"]

    assert await select_entity_names_by_link_count(1, db_session) == ["Popular"]


async def test_select_entity_exists_is_true_for_a_stored_entity(db_session):
    ids = await get_or_create_entities(["NATO"], db_session)

    assert await select_entity_exists(ids["NATO"], db_session) is True


async def test_select_entity_exists_is_false_for_an_unknown_id(db_session):
    assert await select_entity_exists("no-such-entity", db_session) is False


@pytest.fixture
async def other_user_id(db_session):
    user = User(
        email=f"other-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    uid = user.id
    yield uid
    await db_session.rollback()
    await db_session.execute(delete(User).where(User.id == uid))
    await db_session.commit()


async def _entry_with_entities(
    db_session, feed_id: str, external_id: str, names: list[str]
) -> tuple[str, dict[str, str]]:
    """Persists an entry linked to `names`; returns (entry id, {name: entity id})."""
    entry_id = await _make_news_entry(db_session, feed_id, external_id)
    ids = await get_or_create_entities(names, db_session)
    await link_entities_to_news_entry(entry_id, list(ids.values()), db_session)
    return entry_id, ids


async def test_entities_with_rules_is_empty_for_no_entries(db_session, test_user):
    assert (
        await select_entities_with_rules_for_entries([], test_user.id, db_session) == {}
    )


async def test_entities_with_rules_leaves_out_entries_without_entities(
    db_session, test_user, feed_id
):
    entry_id = await _make_news_entry(db_session, feed_id, "ext-bare")

    result = await select_entities_with_rules_for_entries(
        [entry_id], test_user.id, db_session
    )

    assert result == {}


async def test_entities_with_rules_has_a_null_rule_when_the_reader_set_none(
    db_session, test_user, feed_id
):
    entry_id, ids = await _entry_with_entities(db_session, feed_id, "ext-1", ["NATO"])

    result = await select_entities_with_rules_for_entries(
        [entry_id], test_user.id, db_session
    )

    assert result == {
        entry_id: [EntryEntityItem(id=ids["NATO"], name="NATO", rule=None)]
    }


@pytest.mark.parametrize("rule", list(EntityRule))
async def test_entities_with_rules_returns_the_readers_rule(
    db_session, test_user, feed_id, rule
):
    entry_id, ids = await _entry_with_entities(db_session, feed_id, "ext-1", ["NATO"])
    await upsert_entity_preference(test_user.id, ids["NATO"], rule, db_session)

    result = await select_entities_with_rules_for_entries(
        [entry_id], test_user.id, db_session
    )

    assert result == {
        entry_id: [EntryEntityItem(id=ids["NATO"], name="NATO", rule=rule)]
    }


async def test_entities_with_rules_ignores_other_readers_rules(
    db_session, test_user, other_user_id, feed_id
):
    entry_id, ids = await _entry_with_entities(db_session, feed_id, "ext-1", ["NATO"])
    await upsert_entity_preference(
        other_user_id, ids["NATO"], EntityRule.MUTE, db_session
    )

    result = await select_entities_with_rules_for_entries(
        [entry_id], test_user.id, db_session
    )

    assert result[entry_id][0].rule is None


async def test_entities_with_rules_orders_by_name_case_insensitively(
    db_session, test_user, feed_id
):
    entry_id, _ = await _entry_with_entities(
        db_session, feed_id, "ext-1", ["zeta", "Alpha", "beta"]
    )

    result = await select_entities_with_rules_for_entries(
        [entry_id], test_user.id, db_session
    )

    assert [entity.name for entity in result[entry_id]] == ["Alpha", "beta", "zeta"]


async def test_entities_with_rules_groups_several_entries_in_one_call(
    db_session, test_user, feed_id
):
    first_id, first_ids = await _entry_with_entities(
        db_session, feed_id, "ext-1", ["NATO", "Brexit"]
    )
    second_id, second_ids = await _entry_with_entities(
        db_session, feed_id, "ext-2", ["NATO"]
    )
    await upsert_entity_preference(
        test_user.id, first_ids["Brexit"], EntityRule.LESS, db_session
    )

    result = await select_entities_with_rules_for_entries(
        [first_id, second_id], test_user.id, db_session
    )

    assert result == {
        first_id: [
            EntryEntityItem(
                id=first_ids["Brexit"], name="Brexit", rule=EntityRule.LESS
            ),
            EntryEntityItem(id=first_ids["NATO"], name="NATO", rule=None),
        ],
        second_id: [EntryEntityItem(id=second_ids["NATO"], name="NATO", rule=None)],
    }


# --- select_entities_by_name_prefix --------------------------------------


async def _entities_with_article_counts(
    db_session, feed_id: str, counts: dict[str, int]
) -> dict[str, str]:
    """Creates one entity per name in `counts` and links it to that many news
    entries. Returns {name: entity id}."""
    ids = await get_or_create_entities(list(counts), db_session)
    for name, count in counts.items():
        for n in range(count):
            entry_id = await _make_news_entry(db_session, feed_id, f"{name}-{n}")
            await link_entities_to_news_entry(entry_id, [ids[name]], db_session)
    return ids


async def test_select_entities_by_name_prefix_matches_only_names_starting_with_it(
    db_session, feed_id
):
    ids = await _entities_with_article_counts(
        db_session, feed_id, {"NATO": 1, "Nature": 1, "Senate": 1}
    )

    result = await select_entities_by_name_prefix("nat", 10, db_session)

    assert {item.id for item in result} == {ids["NATO"], ids["Nature"]}


async def test_select_entities_by_name_prefix_ignores_case(db_session, feed_id):
    ids = await _entities_with_article_counts(db_session, feed_id, {"NATO": 1})

    for prefix in ("nat", "NAT", "nAt"):
        result = await select_entities_by_name_prefix(prefix, 10, db_session)
        assert [item.id for item in result] == [ids["NATO"]], prefix


async def test_select_entities_by_name_prefix_returns_name_and_article_count(
    db_session, feed_id
):
    ids = await _entities_with_article_counts(db_session, feed_id, {"NATO": 3})

    result = await select_entities_by_name_prefix("na", 10, db_session)

    assert result == [EntitySearchItem(id=ids["NATO"], name="NATO", article_count=3)]


async def test_select_entities_by_name_prefix_orders_by_article_count_then_name(
    db_session, feed_id
):
    await _entities_with_article_counts(
        db_session,
        feed_id,
        {"Nato summit": 1, "NATO": 3, "nation": 1, "National Guard": 2},
    )

    result = await select_entities_by_name_prefix("nat", 10, db_session)

    assert [(item.name, item.article_count) for item in result] == [
        ("NATO", 3),
        ("National Guard", 2),
        ("nation", 1),
        ("Nato summit", 1),
    ]


async def test_select_entities_by_name_prefix_includes_entities_without_articles_last(
    db_session, feed_id
):
    await _entities_with_article_counts(db_session, feed_id, {"Nature": 1})
    await get_or_create_entities(["NATO"], db_session)

    result = await select_entities_by_name_prefix("na", 10, db_session)

    assert [(item.name, item.article_count) for item in result] == [
        ("Nature", 1),
        ("NATO", 0),
    ]


async def test_select_entities_by_name_prefix_applies_the_limit(db_session):
    await get_or_create_entities([f"Name {n:02d}" for n in range(12)], db_session)

    result = await select_entities_by_name_prefix("name", 5, db_session)

    assert [item.name for item in result] == [f"Name {n:02d}" for n in range(5)]


async def test_select_entities_by_name_prefix_treats_like_wildcards_literally(
    db_session,
):
    ids = await get_or_create_entities(
        ["100% Renewable", "1000 Islands", "A_B", "AXB"], db_session
    )

    percent = await select_entities_by_name_prefix("100%", 10, db_session)
    underscore = await select_entities_by_name_prefix("a_", 10, db_session)

    assert [item.id for item in percent] == [ids["100% Renewable"]]
    assert [item.id for item in underscore] == [ids["A_B"]]


async def test_select_entities_by_name_prefix_lowercases_greek_like_postgres(
    db_session,
):
    # Python's "ΚΩΣ".lower() gives "κως" (final sigma); Postgres gives "κωσ".
    # Inserted directly: get_or_create_entities casefolds the trailing "ς" to
    # "σ" and so can't read this name back.
    entity = Entity(name="Κωσταντίνος")
    db_session.add(entity)
    await db_session.commit()

    for prefix in ("ΚΩΣ", "κωσ"):
        result = await select_entities_by_name_prefix(prefix, 10, db_session)
        assert [item.id for item in result] == [entity.id], prefix
