"""Integration tests for `build_news_score_expression` and
`build_affinity_expression` (api/domains/ranking/crud/scoring.py).

Each test isolates one term of the formula

    affinity = tag_weight + region_weight + entity_weight + entity_signal_weight
    score    = affinity + saved_story_weight + 2.0 * (0.5 ** (hours_old / 12))

by holding the other terms equal (or zero) between the entries under
comparison, so a failing test points at exactly one term. Runs against a
real Postgres instance (see tests/integration/conftest.py) since the
expression uses Postgres-specific `GREATEST`/`LEAST`/`POWER`/`EXTRACT` and a
correlated subquery -- behavior that can't be exercised against a mock.

Every entry scored here is tagged (even ones not testing tag_weight
specifically): `build_news_score_expression`'s tag_weight subquery expects
exactly one `news_entry_tags` row per entry (guaranteed in production by
`select_news_entries_excluding_tags`'s WHERE clause, which only lets tagged,
non-muted entries reach the score at all) -- an untagged entry here would
make that subquery return zero rows, i.e. SQL NULL, poisoning the whole sum
(see `test_untagged_article_scores_null`, which pins that down deliberately).

A number of tests below use `hours_old=100_000` (~11 years) for entries that
aren't testing recency itself. That's well past `build_news_score_expression`'s
`_MAX_DECAY_EXPONENT` clamp, so the recency term pins to a fixed, negligible
constant (~1.87e-301) rather than growing without bound -- removing wall-clock
timing jitter from the assertion. It is *not* exactly `0.0`, though: adding it
to a normal-scale value like `1.0` or `-1.0` rounds away invisibly (below a
double's precision at that scale), so those assertions can use plain `==`,
but a total that's supposed to land on `0.0` picks up that residual directly
and needs `pytest.approx(0.0, abs=1e-6)` instead.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi_users.password import PasswordHelper
from sqlalchemy import delete, insert, select

from api.domains.news.crud.entries import insert_news_entries
from api.domains.news.crud.entry_entities import link_entities_to_news_entry
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.ranking.crud.scoring import (
    BREAKING_WEIGHT,
    SAVED_STORY_WEIGHT,
    build_affinity_expression,
    build_news_score_expression,
)
from api.domains.stories.crud.bookmarks import insert_story_bookmark
from api.domains.stories.crud.breaking import update_breaking_verdicts
from api.domains.stories.crud.updates import (
    insert_story_update,
    upsert_standalone_story_update,
)
from api.domains.taxonomy.crud.entities import get_or_create_entities
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
from api.domains.users.crud.entity_preferences import upsert_entity_preference
from api.domains.users.crud.feed_settings import update_user_feed_settings
from api.domains.users.crud.users import replace_user_tag_preferences
from infrastructure.models.news import (
    FeedType,
    NewsEntryModel,
    Region,
    RegionKind,
    RegionRole,
    alliance_memberships,
    news_entry_regions,
)
from infrastructure.models.user import (
    EntityRule,
    RegionPreference,
    TagPreference,
    User,
    UserEntitySignal,
    selected_regions,
)
from scripts.seed_regions import seed_regions


def expected_recency(hours_old: float) -> float:
    """Python mirror of the formula's recency term (RECENCY_WEIGHT=2.0,
    HALF_LIFE_HOURS=12.0, per the feature's spec), including
    `build_news_score_expression`'s `_MAX_DECAY_EXPONENT` clamp -- lets a
    test assert an exact expected number instead of only a relative
    ordering, and stays correct even for a very large `hours_old`."""
    exponent = max(-1000.0, min(1000.0, hours_old / 12.0))
    return 2.0 * 0.5**exponent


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


@pytest.fixture
async def general_tag_id(db_session) -> str:
    """A tag every test entry gets, at the default `normal` preference,
    purely so the tag_weight subquery always finds exactly one row."""
    category = await insert_tag_category("General", db_session)
    tag = await insert_tag("General", category.id, db_session)
    return tag.id


@pytest.fixture
async def other_tag_id(db_session) -> str:
    """A second tag, distinct from `general_tag_id`, so a test can set a
    preference on just one entry's tag without also affecting the other's."""
    category = await insert_tag_category("Other", db_session)
    tag = await insert_tag("Other", category.id, db_session)
    return tag.id


@pytest.fixture
def make_entry(db_session, feed_id, general_tag_id):
    """Factory: persists a news entry at a given age (hours before "now"),
    tagged with `general_tag_id` so it's always eligible for scoring."""

    async def _make_entry(external_id: str, hours_old: float) -> str:
        pub_date = datetime.now(UTC) - timedelta(hours=hours_old)
        item = NewsItem(
            title="A News Title",
            link=f"https://example.com/{external_id}",
            pub_date=pub_date,
            external_id=external_id,
        )
        [created] = await insert_news_entries([item], feed_id, db_session)
        result = await db_session.execute(
            select(NewsEntryModel.id).where(
                NewsEntryModel.external_id == created.external_id
            )
        )
        entry_id = result.scalar_one()
        await set_news_entry_tag(entry_id, general_tag_id, db_session)
        return entry_id

    return _make_entry


async def ids_ordered_by_score(
    user_id, external_ids: list[str], db_session
) -> list[str]:
    """The given entries' `external_id`s, ordered by their personalized
    score for `user_id` (highest first). Filters to `external_ids` so other
    entries in the DB never leak into the assertion."""
    score = build_news_score_expression(user_id)
    stmt = (
        select(NewsEntryModel.external_id)
        .where(NewsEntryModel.external_id.in_(external_ids))
        .order_by(score.desc(), NewsEntryModel.date.desc())
    )
    result = await db_session.execute(stmt)
    return [row[0] for row in result.fetchall()]


async def score_for(user_id, external_id: str, db_session) -> float:
    """The raw personalized score for one entry, by `external_id`. Lets a
    test assert exact equalities (ties, clamp boundaries) that ordering
    alone can't distinguish -- two entries scoring identically still have
    *some* order in a result list, but `score_for` can show they're equal
    for the right reason instead of an accidental tie-breaker win."""
    score = build_news_score_expression(user_id)
    stmt = (
        select(score)
        .select_from(NewsEntryModel)
        .where(NewsEntryModel.external_id == external_id)
    )
    result = await db_session.execute(stmt)
    return result.scalar_one()


async def affinity_for(user_id, external_id: str, db_session) -> float:
    """The raw affinity (the score without its recency term) for one entry,
    by `external_id`. Mirrors `score_for` above."""
    affinity = build_affinity_expression(user_id)
    stmt = (
        select(affinity)
        .select_from(NewsEntryModel)
        .where(NewsEntryModel.external_id == external_id)
    )
    result = await db_session.execute(stmt)
    return result.scalar_one()


@pytest.fixture
async def second_user_id(db_session):
    """A second persisted user, distinct from `test_user`, with zero
    `selected_tags` rows anywhere -- for a test asserting a brand-new
    user's score defaults correctly rather than accidentally reading
    `test_user`'s state. Self-contained teardown (deletes just this row)
    rather than relying on `test_user`'s teardown running -- a test can use
    this fixture without also depending on `test_user`, and the plain
    `delete(User)` here is safe only because nothing in this file ever gives
    `second_user_id` a `selected_tags` row (the whole point of the test using
    it is to leave defaults untouched), so there's no foreign-key row left
    dangling to block the delete."""
    user = User(
        email="fresh-user@example.com",
        hashed_password=PasswordHelper().hash("s3cr3t-password"),
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    try:
        yield user.id
    finally:
        await db_session.execute(delete(User).where(User.id == user.id))
        await db_session.commit()


@pytest.fixture
def link_entity(db_session):
    """Factory: links a (created-if-needed) entity by name to an entry id."""

    async def _link_entity(entry_id: str, entity_name: str) -> None:
        entity_ids = await get_or_create_entities([entity_name], db_session)
        await link_entities_to_news_entry(
            entry_id, list(entity_ids.values()), db_session
        )

    return _link_entity


@pytest.fixture
def set_entity_rule(db_session, test_user):
    """Factory: sets `test_user`'s rule for an entity by name (creating the
    entity if needed) through the KER-190 CRUD."""

    async def _set_entity_rule(entity_name: str, rule: EntityRule) -> None:
        entity_ids = await get_or_create_entities([entity_name], db_session)
        await upsert_entity_preference(
            test_user.id, entity_ids[entity_name], rule, db_session
        )

    return _set_entity_rule


@pytest.fixture
def set_entity_signal(db_session, test_user):
    """Factory: stores a learned signal (KER-197) for an entity by name,
    for `test_user` unless `user_id` is given."""

    async def _set_entity_signal(entity_name: str, weight: float, user_id=None) -> None:
        entity_ids = await get_or_create_entities([entity_name], db_session)
        db_session.add(
            UserEntitySignal(
                user_id=user_id or test_user.id,
                entity_id=entity_ids[entity_name],
                weight=weight,
                computed_at=datetime.now(UTC),
            )
        )
        await db_session.commit()

    return _set_entity_signal


@pytest.fixture
async def region_tree(db_session):
    """A small independent catalog (KER-149): area 'Score Europe' grouping
    countries 'Score France' and 'Score Turkey', plus alliance 'Score EU'
    with France as a member. France's area and EU membership are both
    recorded so the tests can prove scoring ignores them. Returns
    name -> id keyed by role, for readability at call sites."""
    europe = Region(name="Score Europe", kind=RegionKind.AREA, parent_id=None)
    db_session.add(europe)
    await db_session.commit()
    await db_session.refresh(europe)

    eu = Region(name="Score EU", kind=RegionKind.ALLIANCE, parent_id=None)
    france = Region(name="Score France", kind=RegionKind.COUNTRY, parent_id=europe.id)
    turkey = Region(name="Score Turkey", kind=RegionKind.COUNTRY, parent_id=europe.id)
    db_session.add_all([eu, france, turkey])
    await db_session.commit()
    for region in (eu, france, turkey):
        await db_session.refresh(region)

    await db_session.execute(
        insert(alliance_memberships).values(alliance_id=eu.id, country_id=france.id)
    )
    await db_session.commit()

    return {
        "europe": europe.id,
        "eu": eu.id,
        "france": france.id,
        "turkey": turkey.id,
    }


@pytest.fixture
async def seeded_regions(db_session) -> dict[str, str]:
    """The real region catalog from scripts/data/regions.json, seeded with
    the production seeder (including alliance memberships), as name -> id.
    Unlike `region_tree` this tests the catalog we actually ship.
    `db_session` clears `regions` after the test, so nothing leaks."""
    await seed_regions()
    result = await db_session.execute(select(Region.name, Region.id))
    return dict(result.all())


@pytest.fixture
def link_region(db_session):
    """Factory: links a region to an entry with a role, directly via the
    association table -- there is no production function for this yet
    (KER-139 adds one, driven by LLM classification); this is purely a
    test-setup helper, same spirit as `link_entity` above."""

    async def _link_region(entry_id: str, region_id: str, role: RegionRole) -> None:
        await db_session.execute(
            insert(news_entry_regions).values(
                news_entry_id=entry_id, region_id=region_id, role=role
            )
        )
        await db_session.commit()

    return _link_region


@pytest.fixture
def set_region_preference(db_session, test_user):
    """Factory: sets `test_user`'s preference for a region, directly via
    the association table -- there is no production function for this yet
    (KER-141 adds `PUT /me/regions`); this is purely a test-setup helper."""

    async def _set_region_preference(
        region_id: str, preference: RegionPreference
    ) -> None:
        await db_session.execute(
            insert(selected_regions).values(
                region_id=region_id, user_id=test_user.id, preference=preference
            )
        )
        await db_session.commit()

    return _set_region_preference


async def test_priority_tag_outranks_normal_at_equal_recency(
    db_session, test_user, general_tag_id, other_tag_id, make_entry
):
    priority_id = await make_entry("ext-priority", hours_old=5)
    await set_news_entry_tag(priority_id, other_tag_id, db_session)
    await make_entry("ext-normal", hours_old=5)
    await replace_user_tag_preferences(
        test_user.id, {other_tag_id: TagPreference.PRIORITY}, db_session
    )

    order = await ids_ordered_by_score(
        test_user.id, ["ext-priority", "ext-normal"], db_session
    )

    assert order == ["ext-priority", "ext-normal"]


async def test_recency_decay_orders_fresher_first_when_tags_tie(
    db_session, test_user, make_entry
):
    await make_entry("ext-fresh", hours_old=1)
    await make_entry("ext-old", hours_old=36)

    order = await ids_ordered_by_score(
        test_user.id, ["ext-fresh", "ext-old"], db_session
    )

    assert order == ["ext-fresh", "ext-old"]


async def test_muted_tag_weight_equals_normal_since_exclusion_happens_upstream(
    db_session, test_user, other_tag_id, make_entry
):
    """`build_news_score_expression` doesn't special-case `muted` in the
    tag_weight CASE -- only `priority` maps to 1.0, everything else
    (`normal`, an absent row, or `muted`) maps to 0.0. An entry with a muted
    tag scores exactly like one with a normal tag *if* it reaches this
    expression at all -- in production it never does, because
    `select_news_entries_excluding_tags`'s `_has_non_muted_tag` WHERE clause
    (see tests/integration/api/domains/ranking/crud/test_feed.py) filters muted-tag
    entries
    out before scoring runs. This test is what pins that "muting is a
    WHERE-clause concern, not a scoring concern" split.
    """
    muted_id = await make_entry("ext-muted", hours_old=5)
    await set_news_entry_tag(muted_id, other_tag_id, db_session)
    await make_entry("ext-normal", hours_old=5)
    await replace_user_tag_preferences(
        test_user.id, {other_tag_id: TagPreference.MUTED}, db_session
    )

    muted_score = await score_for(test_user.id, "ext-muted", db_session)
    normal_score = await score_for(test_user.id, "ext-normal", db_session)

    # abs=1e-4 absorbs the sub-millisecond timing jitter between when each
    # entry's `date` was captured (real wall-clock time passes between the
    # two `make_entry` calls, so their `hours_old` -- and thus recency terms
    # -- differ by a negligible fraction of an hour); a real scoring bug
    # would produce a difference several orders of magnitude larger than that.
    assert muted_score == pytest.approx(normal_score, abs=1e-4)


async def test_entity_without_a_rule_adds_nothing_to_the_score(
    db_session, test_user, make_entry, link_entity
):
    """An entity the reader set no rule for leaves the score at the recency
    term. `hours_old=100_000` zeroes recency (see module docstring)."""
    entry_id = await make_entry("ext-unseen-entity", hours_old=100_000)
    await link_entity(entry_id, "Never Seen")

    assert await score_for(
        test_user.id, "ext-unseen-entity", db_session
    ) == pytest.approx(0.0, abs=1e-6)


async def test_followed_entity_adds_one(
    db_session, test_user, make_entry, link_entity, set_entity_rule
):
    entry_id = await make_entry("ext-follow", hours_old=100_000)
    await link_entity(entry_id, "Formula 1")
    await set_entity_rule("Formula 1", EntityRule.FOLLOW)

    assert await affinity_for(test_user.id, "ext-follow", db_session) == 1.0


async def test_less_entity_subtracts_a_half(
    db_session, test_user, make_entry, link_entity, set_entity_rule
):
    entry_id = await make_entry("ext-less", hours_old=100_000)
    await link_entity(entry_id, "Celebrity Gossip")
    await set_entity_rule("Celebrity Gossip", EntityRule.LESS)

    assert await affinity_for(test_user.id, "ext-less", db_session) == -0.5


async def test_muted_entity_adds_nothing_since_exclusion_happens_upstream(
    db_session, test_user, make_entry, link_entity, set_entity_rule
):
    """Muted articles are dropped before scoring (Task 2 and Task 3), so
    the weight itself treats `mute` as 0."""
    entry_id = await make_entry("ext-mute-weight", hours_old=100_000)
    await link_entity(entry_id, "Muted Thing")
    await set_entity_rule("Muted Thing", EntityRule.MUTE)

    assert await affinity_for(test_user.id, "ext-mute-weight", db_session) == 0.0


async def test_entity_weights_add_up_per_matching_entity(
    db_session, test_user, make_entry, link_entity, set_entity_rule
):
    """follow (+1) and less (-0.5) on one article sum to 0.5."""
    entry_id = await make_entry("ext-mixed", hours_old=100_000)
    await link_entity(entry_id, "Followed One")
    await link_entity(entry_id, "Less One")
    await set_entity_rule("Followed One", EntityRule.FOLLOW)
    await set_entity_rule("Less One", EntityRule.LESS)

    assert await affinity_for(test_user.id, "ext-mixed", db_session) == 0.5


async def test_entity_weight_is_capped_at_one(
    db_session, test_user, make_entry, link_entity, set_entity_rule
):
    entry_id = await make_entry("ext-cap-high", hours_old=100_000)
    for name in ("Follow A", "Follow B", "Follow C"):
        await link_entity(entry_id, name)
        await set_entity_rule(name, EntityRule.FOLLOW)

    assert await affinity_for(test_user.id, "ext-cap-high", db_session) == 1.0


async def test_entity_weight_is_capped_at_minus_one(
    db_session, test_user, make_entry, link_entity, set_entity_rule
):
    entry_id = await make_entry("ext-cap-low", hours_old=100_000)
    for name in ("Less A", "Less B", "Less C"):
        await link_entity(entry_id, name)
        await set_entity_rule(name, EntityRule.LESS)

    assert await affinity_for(test_user.id, "ext-cap-low", db_session) == -1.0


async def test_another_readers_entity_rule_does_not_count(
    db_session, test_user, second_user_id, make_entry, link_entity, set_entity_rule
):
    entry_id = await make_entry("ext-other-reader", hours_old=100_000)
    await link_entity(entry_id, "Formula 1")
    await set_entity_rule("Formula 1", EntityRule.FOLLOW)

    assert await affinity_for(second_user_id, "ext-other-reader", db_session) == 0.0


async def test_entity_weight_adds_to_the_tag_weight(
    db_session,
    test_user,
    other_tag_id,
    make_entry,
    link_entity,
    set_entity_rule,
):
    """A priority tag (+1) and a followed entity (+1) give affinity 2: the
    entity cap applies to the entity term only, not the whole affinity."""
    entry_id = await make_entry("ext-tag-and-entity", hours_old=100_000)
    await set_news_entry_tag(entry_id, other_tag_id, db_session)
    await replace_user_tag_preferences(
        test_user.id, {other_tag_id: TagPreference.PRIORITY}, db_session
    )
    await link_entity(entry_id, "Formula 1")
    await set_entity_rule("Formula 1", EntityRule.FOLLOW)

    assert await affinity_for(test_user.id, "ext-tag-and-entity", db_session) == 2.0


async def test_a_learned_signal_adds_its_weight(
    db_session, test_user, make_entry, link_entity, set_entity_signal
):
    entry_id = await make_entry("ext-signal", hours_old=100_000)
    await link_entity(entry_id, "Rare Club")
    await set_entity_signal("Rare Club", 0.1)

    assert await affinity_for(test_user.id, "ext-signal", db_session) == pytest.approx(
        0.1
    )


async def test_learned_signals_add_up_per_entity(
    db_session, test_user, make_entry, link_entity, set_entity_signal
):
    entry_id = await make_entry("ext-signals", hours_old=100_000)
    for name, weight in [("Signal A", 0.1), ("Signal B", 0.15)]:
        await link_entity(entry_id, name)
        await set_entity_signal(name, weight)

    assert await affinity_for(test_user.id, "ext-signals", db_session) == pytest.approx(
        0.25
    )


async def test_learned_signals_are_capped_at_point_three(
    db_session, test_user, make_entry, link_entity, set_entity_signal
):
    entry_id = await make_entry("ext-signal-cap", hours_old=100_000)
    for name in ("Signal A", "Signal B", "Signal C"):
        await link_entity(entry_id, name)
        await set_entity_signal(name, 0.15)

    assert await affinity_for(
        test_user.id, "ext-signal-cap", db_session
    ) == pytest.approx(0.3)


async def test_a_muted_entity_gets_no_signal(
    db_session, test_user, make_entry, link_entity, set_entity_rule, set_entity_signal
):
    entry_id = await make_entry("ext-signal-muted", hours_old=100_000)
    await link_entity(entry_id, "Muted Club")
    await set_entity_signal("Muted Club", 0.1)
    await set_entity_rule("Muted Club", EntityRule.MUTE)

    assert await affinity_for(test_user.id, "ext-signal-muted", db_session) == 0.0


async def test_a_less_entity_gets_no_signal(
    db_session, test_user, make_entry, link_entity, set_entity_rule, set_entity_signal
):
    entry_id = await make_entry("ext-signal-less", hours_old=100_000)
    await link_entity(entry_id, "Less Club")
    await set_entity_signal("Less Club", 0.1)
    await set_entity_rule("Less Club", EntityRule.LESS)

    assert await affinity_for(test_user.id, "ext-signal-less", db_session) == -0.5


async def test_a_follow_outweighs_the_largest_signal(
    db_session, test_user, make_entry, link_entity, set_entity_rule, set_entity_signal
):
    followed = await make_entry("ext-followed", hours_old=100_000)
    await link_entity(followed, "Followed Club")
    await set_entity_rule("Followed Club", EntityRule.FOLLOW)
    learned = await make_entry("ext-learned", hours_old=100_000)
    for name in ("Signal A", "Signal B", "Signal C"):
        await link_entity(learned, name)
        await set_entity_signal(name, 0.15)

    assert await ids_ordered_by_score(
        test_user.id, ["ext-learned", "ext-followed"], db_session
    ) == ["ext-followed", "ext-learned"]


async def test_another_readers_signal_does_not_count(
    db_session,
    test_user,
    second_user_id,
    make_entry,
    link_entity,
    set_entity_signal,
):
    entry_id = await make_entry("ext-signal-other", hours_old=100_000)
    await link_entity(entry_id, "Rare Club")
    await set_entity_signal("Rare Club", 0.1)

    assert await affinity_for(second_user_id, "ext-signal-other", db_session) == 0.0


async def test_neutral_entry_scores_exactly_the_recency_term(
    db_session, test_user, make_entry
):
    """A "normal tag preference, no entities" entry -- fully neutral on
    every non-recency term -- scores exactly `expected_recency`, the one
    test in this file that checks the recency term's actual number rather
    than just relative ordering."""
    await make_entry("ext-neutral", hours_old=5)

    score = await score_for(test_user.id, "ext-neutral", db_session)

    assert score == pytest.approx(expected_recency(5), abs=1e-4)


async def test_score_reflects_a_preference_change_immediately(
    db_session, test_user, other_tag_id, make_entry
):
    """The score is recomputed live from current table state on every
    query, never snapshotted: setting the entry's tag to priority adds
    1.0 on the very next read."""
    entry_id = await make_entry("ext-changed-preference", hours_old=5)
    await set_news_entry_tag(entry_id, other_tag_id, db_session)
    score_before = await score_for(test_user.id, "ext-changed-preference", db_session)

    await replace_user_tag_preferences(
        test_user.id, {other_tag_id: TagPreference.PRIORITY}, db_session
    )
    score_after = await score_for(test_user.id, "ext-changed-preference", db_session)

    # abs=1e-3 absorbs the recency drift between the two reads.
    assert score_after == pytest.approx(score_before + 1.0, abs=1e-3)


async def test_untagged_article_scores_null(db_session, test_user, feed_id):
    """An entry with no tag at all makes the tag_weight subquery return zero
    rows -- SQL NULL -- which poisons the whole `+` expression to NULL.
    Production never actually reaches this: `select_news_entries_excluding_
    tags`'s `_has_non_muted_tag` WHERE clause (api/domains/ranking/crud/feed.py)
    requires
    `NewsEntryModel.tags.any()`, so an untagged entry is filtered out before
    scoring ever runs. This test pins down that NULL is genuinely what
    happens if something ever did call this expression on an untagged row,
    so a future caller isn't silently surprised by it."""
    item = NewsItem(
        title="Untagged",
        link="https://example.com/untagged",
        pub_date=datetime.now(UTC) - timedelta(hours=5),
        external_id="ext-untagged",
    )
    await insert_news_entries([item], feed_id, db_session)

    assert await score_for(test_user.id, "ext-untagged", db_session) is None


async def test_future_dated_article_scores_higher_than_a_fresh_one(
    db_session, test_user, make_entry
):
    """A `date` in the future (a misbehaving feed, most plausibly) makes
    `hours_old` negative. `POWER` handles a negative exponent fine
    (0.5 ** negative > 1), so the recency term just keeps climbing past 2.0
    instead of erroring -- this pins that down as consistent, unsurprising
    behavior rather than an untested crash risk."""
    await make_entry("ext-future", hours_old=-2)
    await make_entry("ext-fresh", hours_old=0.1)

    order = await ids_ordered_by_score(
        test_user.id, ["ext-future", "ext-fresh"], db_session
    )

    assert order == ["ext-future", "ext-fresh"]


async def test_timezone_naive_pub_date_does_not_crash_scoring(
    db_session, test_user, feed_id, general_tag_id
):
    """`NewsEntryModel.date` is a `timestamptz` column (infrastructure/
    models/news.py), but `NewsItem.pub_date` has no validator enforcing
    timezone-awareness -- a misbehaving feed reader could hand
    `insert_news_entries` a naive `datetime`. This confirms that doesn't
    blow up `build_news_score_expression`'s `EXTRACT(EPOCH FROM now() -
    date)` arithmetic; asyncpg/Postgres accept a naive value (treating it as
    the session's own timezone) rather than raising. Deliberately loose on
    the exact resulting number -- the point is "doesn't crash or return
    NULL/NaN", not pinning down timezone-inference semantics this test
    doesn't control."""
    naive_pub_date = (datetime.now(UTC) - timedelta(hours=5)).replace(tzinfo=None)
    item = NewsItem(
        title="Naive Timestamp",
        link="https://example.com/naive",
        pub_date=naive_pub_date,
        external_id="ext-naive",
    )
    [created] = await insert_news_entries([item], feed_id, db_session)
    entry_id = (
        await db_session.execute(
            select(NewsEntryModel.id).where(
                NewsEntryModel.external_id == created.external_id
            )
        )
    ).scalar_one()
    await set_news_entry_tag(entry_id, general_tag_id, db_session)

    score = await score_for(test_user.id, "ext-naive", db_session)

    assert score is not None
    assert isinstance(score, float)


async def test_identical_inputs_produce_identical_scores(
    db_session, test_user, feed_id, general_tag_id
):
    """Two entries with the exact same `date`, same tag, and no entities
    score bit-for-bit identically -- a real tie, not an accidental
    near-miss. Which of the two then sorts first is left to the
    `date DESC` tie-breaker and, beyond that, the database -- not this
    expression's concern, and not asserted here."""
    shared_pub_date = datetime.now(UTC) - timedelta(hours=5)
    items = [
        NewsItem(
            title="A News Title",
            link="https://example.com/ext-twin-a",
            pub_date=shared_pub_date,
            external_id="ext-twin-a",
        ),
        NewsItem(
            title="A News Title",
            link="https://example.com/ext-twin-b",
            pub_date=shared_pub_date,
            external_id="ext-twin-b",
        ),
    ]
    await insert_news_entries(items, feed_id, db_session)
    for external_id in ("ext-twin-a", "ext-twin-b"):
        entry_id = (
            await db_session.execute(
                select(NewsEntryModel.id).where(
                    NewsEntryModel.external_id == external_id
                )
            )
        ).scalar_one()
        await set_news_entry_tag(entry_id, general_tag_id, db_session)

    score_a = await score_for(test_user.id, "ext-twin-a", db_session)
    score_b = await score_for(test_user.id, "ext-twin-b", db_session)

    assert score_a == score_b


async def test_new_user_with_no_preferences_scores_pure_recency(
    db_session, second_user_id, make_entry
):
    """A brand-new user_id with zero `selected_tags` rows anywhere scores
    an entry on recency alone -- proving the defaults aren't accidentally
    reading `test_user`'s state (every other test in this file scores
    against `test_user`; this is the one test using a second, untouched
    user)."""
    await make_entry("ext-for-fresh-user", hours_old=100_000)

    assert await score_for(
        second_user_id, "ext-for-fresh-user", db_session
    ) == pytest.approx(0.0, abs=1e-6)


async def test_every_tag_muted_still_scores_the_entrys_own_tag_correctly(
    db_session, test_user, general_tag_id, other_tag_id, make_entry
):
    """Muting *every* tag in the system (not just the entry's own tag)
    still resolves the entry's tag_weight to 0.0 -- proving the CASE only
    ever looks at this entry's own tag, with no cross-tag leakage from the
    others also being muted."""
    category = await insert_tag_category("Third", db_session)
    third_tag = await insert_tag("Third", category.id, db_session)
    entry_id = await make_entry("ext-all-muted", hours_old=100_000)
    await set_news_entry_tag(entry_id, other_tag_id, db_session)
    await replace_user_tag_preferences(
        test_user.id,
        {
            general_tag_id: TagPreference.MUTED,
            other_tag_id: TagPreference.MUTED,
            third_tag.id: TagPreference.MUTED,
        },
        db_session,
    )

    assert await score_for(test_user.id, "ext-all-muted", db_session) == pytest.approx(
        0.0, abs=1e-6
    )


async def test_region_weight_is_zero_with_no_preference(
    db_session, test_user, region_tree, make_entry, link_region
):
    entry_id = await make_entry("ext-region-no-pref", hours_old=100_000)
    await link_region(entry_id, region_tree["france"], RegionRole.SUBJECT)

    assert await score_for(
        test_user.id, "ext-region-no-pref", db_session
    ) == pytest.approx(0.0, abs=1e-6)


async def test_alliance_preference_does_not_reach_a_member_country(
    db_session, test_user, region_tree, make_entry, link_region, set_region_preference
):
    """France is an EU member, but an entry tagged only "France" is not an
    EU story: the EU preference doesn't apply (KER-149)."""
    entry_id = await make_entry("ext-region-member-only", hours_old=100_000)
    await link_region(entry_id, region_tree["france"], RegionRole.SUBJECT)
    await set_region_preference(region_tree["eu"], RegionPreference.PRIORITY)

    assert await score_for(
        test_user.id, "ext-region-member-only", db_session
    ) == pytest.approx(0.0, abs=1e-6)


async def test_country_and_alliance_on_one_entry_both_count(
    db_session, test_user, region_tree, make_entry, link_region, set_region_preference
):
    """ "EU fines a French company": EU (subject, priority -> +1.0) and
    France (involved, fewer -> 0.5 * -0.5 = -0.25). Neither overrides the
    other -- the boost and the demotion combine to 0.75."""
    entry_id = await make_entry("ext-region-both-count", hours_old=100_000)
    await link_region(entry_id, region_tree["eu"], RegionRole.SUBJECT)
    await link_region(entry_id, region_tree["france"], RegionRole.INVOLVED)
    await set_region_preference(region_tree["eu"], RegionPreference.PRIORITY)
    await set_region_preference(region_tree["france"], RegionPreference.FEWER)

    assert await score_for(
        test_user.id, "ext-region-both-count", db_session
    ) == pytest.approx(0.75, abs=1e-6)


async def test_mentioned_role_contributes_zero_regardless_of_preference(
    db_session, test_user, region_tree, make_entry, link_region, set_region_preference
):
    entry_id = await make_entry("ext-region-mentioned", hours_old=100_000)
    await link_region(entry_id, region_tree["france"], RegionRole.MENTIONED)
    await set_region_preference(region_tree["france"], RegionPreference.PRIORITY)

    assert await score_for(
        test_user.id, "ext-region-mentioned", db_session
    ) == pytest.approx(0.0, abs=1e-6)


async def test_involved_role_outranks_no_region_at_equal_recency(
    db_session, test_user, region_tree, make_entry, link_region, set_region_preference
):
    with_region_id = await make_entry("ext-region-involved", hours_old=5)
    await link_region(with_region_id, region_tree["turkey"], RegionRole.INVOLVED)
    await make_entry("ext-region-bland", hours_old=5)
    await set_region_preference(region_tree["turkey"], RegionPreference.PRIORITY)

    order = await ids_ordered_by_score(
        test_user.id, ["ext-region-involved", "ext-region-bland"], db_session
    )

    assert order == ["ext-region-involved", "ext-region-bland"]


async def test_area_tag_is_hardcoded_zero_even_with_a_priority_preference(
    db_session, test_user, region_tree, make_entry, link_region, set_region_preference
):
    """Areas only group countries: an area tag (left over from before
    KER-149) scores exactly 0.0 even when the reader set it to priority."""
    await set_region_preference(region_tree["europe"], RegionPreference.PRIORITY)
    entry_id = await make_entry("ext-region-area-immune", hours_old=100_000)
    await link_region(entry_id, region_tree["europe"], RegionRole.SUBJECT)

    assert await score_for(
        test_user.id, "ext-region-area-immune", db_session
    ) == pytest.approx(0.0, abs=1e-6)


async def test_multiple_regions_combine_via_separate_pos_and_neg_not_average(
    db_session, test_user, region_tree, make_entry, link_region, set_region_preference
):
    """One entry tagged with both `France` (subject, fewer -> -0.5) and
    `EU` (involved, priority -> role_w 0.5 * w 1.0 = 0.5). If the
    formula averaged or maxed instead of summing pos and neg separately,
    this wouldn't land on exactly 0.0."""
    entry_id = await make_entry("ext-region-combined", hours_old=100_000)
    await link_region(entry_id, region_tree["france"], RegionRole.SUBJECT)
    await link_region(entry_id, region_tree["eu"], RegionRole.INVOLVED)
    await set_region_preference(region_tree["france"], RegionPreference.FEWER)
    await set_region_preference(region_tree["eu"], RegionPreference.PRIORITY)

    assert await score_for(
        test_user.id, "ext-region-combined", db_session
    ) == pytest.approx(0.0, abs=1e-6)


async def test_entry_with_no_regions_scores_region_weight_as_exactly_zero(
    db_session, test_user, feed_id
):
    """An entry with zero `news_entry_regions` rows at all scores
    `region_weight` as exactly 0.0, not NULL -- unlike `tag_weight`'s
    deliberate NULL-on-untagged behavior (test_untagged_article_scores_
    null above), region_weight must never poison the rest of the `+`
    sum just because an entry happens to carry no regions (the common
    case for everything until KER-139 ships)."""
    item = NewsItem(
        title="No Regions",
        link="https://example.com/no-regions",
        pub_date=datetime.now(UTC) - timedelta(hours=100_000),
        external_id="ext-region-none-at-all",
    )
    await insert_news_entries([item], feed_id, db_session)
    category = await insert_tag_category("Region None Category", db_session)
    tag = await insert_tag("Region None Tag", category.id, db_session)
    entry_id = (
        await db_session.execute(
            select(NewsEntryModel.id).where(
                NewsEntryModel.external_id == "ext-region-none-at-all"
            )
        )
    ).scalar_one()
    await set_news_entry_tag(entry_id, tag.id, db_session)

    assert await score_for(
        test_user.id, "ext-region-none-at-all", db_session
    ) == pytest.approx(0.0, abs=1e-6)


async def test_new_user_with_no_region_preferences_scores_region_weight_zero(
    db_session, second_user_id, region_tree, make_entry, link_region
):
    entry_id = await make_entry("ext-region-fresh-user", hours_old=100_000)
    await link_region(entry_id, region_tree["france"], RegionRole.SUBJECT)

    assert await score_for(
        second_user_id, "ext-region-fresh-user", db_session
    ) == pytest.approx(0.0, abs=1e-6)


async def test_eu_preference_does_not_reach_danish_article_in_seeded_catalog(
    db_session,
    test_user,
    seeded_regions,
    make_entry,
    link_region,
    set_region_preference,
):
    """Denmark is an EU member in the shipped catalog, but a story tagged
    only "Denmark" is not an EU story, so an EU preference doesn't apply."""
    entry_id = await make_entry("ext-denmark-eu", hours_old=100_000)
    await link_region(entry_id, seeded_regions["Denmark"], RegionRole.SUBJECT)
    await set_region_preference(seeded_regions["EU"], RegionPreference.FEWER)

    assert await score_for(test_user.id, "ext-denmark-eu", db_session) == (
        pytest.approx(0.0, abs=1e-6)
    )


async def test_nato_preference_applies_to_article_tagged_nato_in_seeded_catalog(
    db_session,
    test_user,
    seeded_regions,
    make_entry,
    link_region,
    set_region_preference,
):
    """ "NATO leaders meet in Vilnius": NATO (subject) carries the NATO
    preference; Lithuania (mentioned) contributes nothing."""
    entry_id = await make_entry("ext-nato-summit", hours_old=100_000)
    await link_region(entry_id, seeded_regions["NATO"], RegionRole.SUBJECT)
    await link_region(entry_id, seeded_regions["Lithuania"], RegionRole.MENTIONED)
    await set_region_preference(seeded_regions["NATO"], RegionPreference.PRIORITY)

    assert await score_for(test_user.id, "ext-nato-summit", db_session) == (
        pytest.approx(1.0, abs=1e-6)
    )


async def test_affinity_of_a_fresh_neutral_entry_is_exactly_zero(
    db_session, test_user, make_entry
):
    """A brand-new article with no preferences or regions scores ~2.0 (all
    recency), but its affinity has no recency term at all."""
    await make_entry("ext-affinity-fresh", hours_old=0)

    assert await affinity_for(test_user.id, "ext-affinity-fresh", db_session) == 0.0


async def test_affinity_is_the_same_for_a_fresh_and_an_old_entry(
    db_session, test_user, other_tag_id, make_entry
):
    """Two articles that match the reader equally get equal affinity,
    however far apart in age they are."""
    fresh_id = await make_entry("ext-affinity-new", hours_old=1)
    old_id = await make_entry("ext-affinity-old", hours_old=72)
    await set_news_entry_tag(fresh_id, other_tag_id, db_session)
    await set_news_entry_tag(old_id, other_tag_id, db_session)
    await replace_user_tag_preferences(
        test_user.id, {other_tag_id: TagPreference.PRIORITY}, db_session
    )

    assert await affinity_for(test_user.id, "ext-affinity-new", db_session) == 1.0
    assert await affinity_for(test_user.id, "ext-affinity-old", db_session) == 1.0


async def test_score_is_affinity_plus_recency(
    db_session,
    test_user,
    other_tag_id,
    region_tree,
    make_entry,
    link_region,
    set_region_preference,
):
    """Both affinity terms set to +1.0 (priority tag, priority subject
    region), at 12 h old so recency is exactly 1.0: affinity is 2.0 and
    the score adds recency on top of it. The 1e-3 tolerance absorbs the
    seconds between inserting the row and scoring it."""
    entry_id = await make_entry("ext-affinity-sum", hours_old=12)
    await set_news_entry_tag(entry_id, other_tag_id, db_session)
    await replace_user_tag_preferences(
        test_user.id, {other_tag_id: TagPreference.PRIORITY}, db_session
    )
    await link_region(entry_id, region_tree["france"], RegionRole.SUBJECT)
    await set_region_preference(region_tree["france"], RegionPreference.PRIORITY)

    affinity = await affinity_for(test_user.id, "ext-affinity-sum", db_session)
    score = await score_for(test_user.id, "ext-affinity-sum", db_session)

    assert affinity == pytest.approx(2.0, abs=1e-6)
    assert score - affinity == pytest.approx(expected_recency(12), abs=1e-3)


async def test_an_article_of_a_saved_story_scores_the_saved_story_weight(
    db_session, test_user, make_entry, general_tag_id
):
    """`hours_old=100_000` zeroes recency (see module docstring)."""
    entry_id = await make_entry("ext-saved", hours_old=100_000)
    await upsert_standalone_story_update(entry_id, general_tag_id, db_session)
    await insert_story_bookmark(test_user.id, entry_id, db_session)

    assert await score_for(test_user.id, "ext-saved", db_session) == (
        pytest.approx(SAVED_STORY_WEIGHT, abs=1e-6)
    )
    # Top stories adds the same weight itself (KER-243), so affinity leaves
    # it out.
    assert await affinity_for(test_user.id, "ext-saved", db_session) == pytest.approx(
        0.0, abs=1e-6
    )


async def test_every_article_of_a_saved_story_gets_the_boost(
    db_session, test_user, make_entry, general_tag_id
):
    first = await make_entry("ext-arc-1", hours_old=100_000)
    second = await make_entry("ext-arc-2", hours_old=100_000)
    story_id = await insert_story_update(
        "Arc", general_tag_id, [first, second], db_session
    )
    await insert_story_bookmark(test_user.id, story_id, db_session)

    for external_id in ("ext-arc-1", "ext-arc-2"):
        assert await score_for(test_user.id, external_id, db_session) == (
            pytest.approx(SAVED_STORY_WEIGHT, abs=1e-6)
        )


async def test_another_readers_saved_story_does_not_count(
    db_session, test_user, second_user_id, make_entry, general_tag_id
):
    entry_id = await make_entry("ext-theirs", hours_old=100_000)
    await upsert_standalone_story_update(entry_id, general_tag_id, db_session)
    await insert_story_bookmark(second_user_id, entry_id, db_session)

    assert await score_for(test_user.id, "ext-theirs", db_session) == pytest.approx(
        0.0, abs=1e-6
    )
    assert await score_for(second_user_id, "ext-theirs", db_session) == (
        pytest.approx(SAVED_STORY_WEIGHT, abs=1e-6)
    )


async def test_an_article_without_a_story_gets_no_boost(
    db_session, test_user, make_entry
):
    await make_entry("ext-no-story", hours_old=100_000)

    assert await score_for(test_user.id, "ext-no-story", db_session) == pytest.approx(
        0.0, abs=1e-6
    )


@pytest.fixture
def make_breaking_entry(db_session, make_entry, general_tag_id):
    """Factory: an entry in its own story update, flagged breaking (or not)
    as if `flag-breaking-updates` had judged it."""

    async def _make(external_id: str, hours_old: float, breaking: bool = True):
        entry_id = await make_entry(external_id, hours_old=hours_old)
        # A standalone story's update is keyed by the entry's id.
        await upsert_standalone_story_update(entry_id, general_tag_id, db_session)
        await update_breaking_verdicts(
            {entry_id: breaking}, datetime.now(UTC), db_session
        )
        return entry_id

    return _make


async def test_a_breaking_article_scores_the_breaking_weight(
    db_session, test_user, make_breaking_entry
):
    await make_breaking_entry("ext-quake", hours_old=2)

    score = await score_for(test_user.id, "ext-quake", db_session)

    assert score == pytest.approx(expected_recency(2) + BREAKING_WEIGHT, abs=1e-3)
    # Top stories adds the weight itself (KER-264), so affinity leaves it out.
    assert await affinity_for(test_user.id, "ext-quake", db_session) == (
        pytest.approx(0.0, abs=1e-6)
    )


async def test_an_article_not_judged_breaking_gets_no_boost(
    db_session, test_user, make_breaking_entry
):
    await make_breaking_entry("ext-calm", hours_old=2, breaking=False)

    score = await score_for(test_user.id, "ext-calm", db_session)

    assert score == pytest.approx(expected_recency(2), abs=1e-3)


async def test_the_breaking_boost_ends_24_hours_after_the_first_article(
    db_session, test_user, make_breaking_entry
):
    await make_breaking_entry("ext-old-quake", hours_old=25)

    score = await score_for(test_user.id, "ext-old-quake", db_session)

    assert score == pytest.approx(expected_recency(25), abs=1e-3)


async def test_a_reader_who_turned_breaking_news_off_gets_no_boost(
    db_session, test_user, make_breaking_entry
):
    await make_breaking_entry("ext-quake-off", hours_old=2)
    await update_user_feed_settings(
        test_user.id, db_session, include_breaking_news=False
    )

    score = await score_for(test_user.id, "ext-quake-off", db_session)

    assert score == pytest.approx(expected_recency(2), abs=1e-3)


async def test_breaking_news_outranks_a_fewer_region_and_a_fresher_article(
    db_session,
    test_user,
    make_entry,
    make_breaking_entry,
    region_tree,
    link_region,
    set_region_preference,
):
    """The point of the boost: a disaster in a region the reader set to
    Fewer still rises above ordinary, fresher news."""
    quake = await make_breaking_entry("ext-quake-far", hours_old=6)
    await link_region(quake, region_tree["france"], RegionRole.SUBJECT)
    await set_region_preference(region_tree["france"], RegionPreference.FEWER)
    await make_entry("ext-ordinary", hours_old=0.5)

    ordered = await ids_ordered_by_score(
        test_user.id, ["ext-quake-far", "ext-ordinary"], db_session
    )

    assert ordered == ["ext-quake-far", "ext-ordinary"]
