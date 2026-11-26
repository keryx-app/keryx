"""Integration tests for the per-reader briefing scoring queries:
api/crud/briefing_scores.py, the positive-weight queries in
api/crud/news_scoring.py, and select_story_candidates."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import insert

from api.crud.briefing_scores import (
    select_candidate_entry_affinities,
    select_candidate_item_ids_with_entities,
    select_entry_match_facts,
    select_item_ids_with_entities,
    select_top_candidate_entry_affinities,
)
from api.crud.entity_preferences import upsert_entity_preference
from api.crud.news_groups import create_news_group
from api.crud.news_scoring import (
    select_positive_region_ids,
)
from api.crud.story_candidates import (
    replace_top_story_candidates,
    select_story_candidates,
)
from api.crud.users import replace_user_tag_preferences
from infrastructure.models.news import RegionKind, RegionRole
from infrastructure.models.user import (
    EntityRule,
    RegionPreference,
    TagPreference,
    UserEntitySignal,
    selected_regions,
)
from tests.integration.api.briefing_helpers import BriefingWorld, candidate_row


async def set_region_preference(db, user_id, region_id, preference) -> None:
    await db.execute(
        insert(selected_regions).values(
            region_id=region_id, user_id=user_id, preference=preference
        )
    )
    await db.commit()


async def test_positive_regions_are_the_priority_regions(db_session, test_user):
    world = BriefingWorld(db_session)
    tag = await world.tag("Politics")
    france = await world.region("Score France")
    germany = await world.region("Score Germany")
    italy = await world.region("Score Italy")
    spain = await world.region("Score Spain")
    europe = await world.region("Score Europe", RegionKind.AREA)
    await set_region_preference(
        db_session, test_user.id, france, RegionPreference.PRIORITY
    )
    await set_region_preference(
        db_session, test_user.id, germany, RegionPreference.FEWER
    )
    await set_region_preference(db_session, test_user.id, italy, RegionPreference.FEWER)
    await set_region_preference(
        db_session, test_user.id, europe, RegionPreference.PRIORITY
    )
    # A region with stories but no preference (Spain) is not positive.
    entry = await world.entry(tag)
    await world.link_region(entry, spain, RegionRole.SUBJECT)

    positive = await select_positive_region_ids(test_user.id, db_session)

    assert positive == {france}


async def test_entry_affinities_cover_only_candidate_stories(db_session, test_user):
    world = BriefingWorld(db_session)
    politics = await world.tag("Politics")
    sport = await world.tag("Sport")
    await replace_user_tag_preferences(
        test_user.id, {politics: TagPreference.PRIORITY}, db_session
    )
    grouped_a = await world.entry(politics, source="Source A")
    grouped_b = await world.entry(politics, source="Source B")
    group_id = await create_news_group(
        "Story", politics, [grouped_a, grouped_b], db_session
    )
    standalone = await world.entry(sport)
    await world.entry(sport)  # not a candidate
    await world.candidates(
        [candidate_row(group_id, politics), candidate_row(standalone, sport)]
    )

    rows = await select_candidate_entry_affinities(test_user.id, db_session)

    by_entry = {row.entry_id: row for row in rows}
    assert set(by_entry) == {grouped_a, grouped_b, standalone}
    assert by_entry[grouped_a].item_id == group_id
    assert by_entry[standalone].item_id == standalone
    assert by_entry[grouped_a].affinity == 1.0
    assert by_entry[standalone].affinity == 0.0


async def test_entry_match_facts_list_what_made_an_entry_relevant(
    db_session, test_user
):
    world = BriefingWorld(db_session)
    ai = await world.tag("Match AI")
    france = await world.region("Match France")
    await replace_user_tag_preferences(
        test_user.id, {ai: TagPreference.PRIORITY}, db_session
    )
    await set_region_preference(
        db_session, test_user.id, france, RegionPreference.PRIORITY
    )
    full = await world.entry(ai)
    await world.link_region(full, france, RegionRole.SUBJECT)
    await world.link_entity(full, "Match NATO")
    mentioned = await world.entry(ai)
    await world.link_region(mentioned, france, RegionRole.MENTIONED)

    facts = await select_entry_match_facts([full, mentioned], test_user.id, db_session)

    assert facts[full].tags == ["Match AI"]
    assert facts[full].regions == ["Match France"]
    assert facts[full].entities == []
    assert facts[mentioned].regions == []
    assert await select_entry_match_facts([], test_user.id, db_session) == {}


async def test_select_story_candidates_returns_every_row(db_session, test_user):
    world = BriefingWorld(db_session)
    tag = await world.tag("Politics")
    await world.candidates(
        [
            candidate_row("story-b", tag, candidate_id="story-a"),
            candidate_row("story-a", tag),
        ]
    )

    rows = await select_story_candidates(db_session)

    assert [(r.item_id, r.candidate_id) for r in rows] == [
        ("story-a", "story-a"),
        ("story-b", "story-a"),
    ]


async def test_match_facts_list_only_followed_entities(db_session, test_user):
    """Only `follow` explains a match. `less` and `mute` never say "you
    follow", and neither does an entity without a rule."""
    world = BriefingWorld(db_session)
    tag = await world.tag("Entity Facts")
    entry = await world.entry(tag)
    followed_b = await world.link_entity(entry, "Zeta Followed")
    followed_a = await world.link_entity(entry, "Alpha Followed")
    less = await world.link_entity(entry, "Less Entity")
    muted = await world.link_entity(entry, "Muted Entity")
    await world.link_entity(entry, "No Rule")
    for entity_id, rule in [
        (followed_b, EntityRule.FOLLOW),
        (followed_a, EntityRule.FOLLOW),
        (less, EntityRule.LESS),
        (muted, EntityRule.MUTE),
    ]:
        await upsert_entity_preference(test_user.id, entity_id, rule, db_session)

    facts = await select_entry_match_facts([entry], test_user.id, db_session)

    assert facts[entry].entities == ["Alpha Followed", "Zeta Followed"]


async def test_entry_affinities_include_the_entity_weight(db_session, test_user):
    world = BriefingWorld(db_session)
    tag = await world.tag("Entity Affinity")
    entry = await world.entry(tag)
    entity = await world.link_entity(entry, "Formula 1")
    await upsert_entity_preference(test_user.id, entity, EntityRule.FOLLOW, db_session)
    await world.candidates([candidate_row(entry, tag)])

    [row] = await select_candidate_entry_affinities(test_user.id, db_session)

    assert row.affinity == 1.0
    assert row.explicit_affinity == 1.0


async def test_candidate_item_ids_with_entities_cover_groups_and_standalone_stories(
    db_session, test_user
):
    world = BriefingWorld(db_session)
    tag = await world.tag("Entity Items")
    grouped = await world.entry(tag, source="Source A")
    other_grouped = await world.entry(tag, source="Source B")
    group_id = await world.group("Story", tag, [grouped, other_grouped])
    standalone = await world.entry(tag)
    clean = await world.entry(tag)
    not_candidate = await world.entry(tag)
    muted = await world.link_entity(grouped, "Muted Person")
    await world.link_entity(standalone, "Muted Person")
    await world.link_entity(not_candidate, "Muted Person")
    await world.candidates(
        [
            candidate_row(group_id, tag),
            candidate_row(standalone, tag),
            candidate_row(clean, tag),
        ]
    )

    item_ids = await select_candidate_item_ids_with_entities([muted], db_session)

    assert item_ids == {group_id, standalone}
    assert await select_candidate_item_ids_with_entities([], db_session) == set()


async def test_a_learned_signal_raises_affinity_but_never_says_you_follow(
    db_session, test_user
):
    """KER-197: the signal nudges ranking quietly. It must never show up as
    "you follow X" in the Briefing's Matched line."""
    world = BriefingWorld(db_session)
    tag = await world.tag("Signal Facts")
    entry = await world.entry(tag)
    entity = await world.link_entity(entry, "Rare Club")
    db_session.add(
        UserEntitySignal(
            user_id=test_user.id,
            entity_id=entity,
            weight=0.1,
            computed_at=datetime.now(UTC),
        )
    )
    await db_session.commit()
    await world.candidates([candidate_row(entry, tag)])

    [row] = await select_candidate_entry_affinities(test_user.id, db_session)
    facts = await select_entry_match_facts([entry], test_user.id, db_session)

    assert row.affinity == pytest.approx(0.1)
    assert row.explicit_affinity == pytest.approx(0.0)
    assert facts[entry].entities == []


async def test_top_candidate_entry_affinities_cover_the_periods_stored_stories(
    db_session, test_user
):
    world = BriefingWorld(db_session)
    tag = await world.tag("Top Affinity")
    await replace_user_tag_preferences(
        test_user.id, {tag: TagPreference.PRIORITY}, db_session
    )
    # A stored group brings all its entries, old ones included.
    recent = await world.entry(tag, source="Source A", hours_old=2)
    old_in_group = await world.entry(tag, source="Source B", hours_old=24 * 20)
    group_id = await world.group("Long story", tag, [recent, old_in_group])
    week_old = await world.entry(tag, hours_old=24 * 6)
    month_old = await world.entry(tag, hours_old=24 * 20)
    await replace_top_story_candidates(
        {
            "week": [candidate_row(group_id, tag), candidate_row(week_old, tag)],
            "month": [candidate_row(month_old, tag)],
        },
        datetime.now(UTC),
        db_session,
    )

    rows = await select_top_candidate_entry_affinities("week", test_user.id, db_session)

    by_entry = {row.entry_id: row for row in rows}
    assert set(by_entry) == {recent, old_in_group, week_old}
    assert by_entry[old_in_group].item_id == group_id
    assert by_entry[week_old].item_id == week_old
    assert by_entry[recent].affinity == 1.0


async def test_item_ids_with_entities_cover_any_story_not_just_candidates(
    db_session, test_user
):
    world = BriefingWorld(db_session)
    tag = await world.tag("Entity Items Any")
    grouped = await world.entry(tag, source="Source A")
    other = await world.entry(tag, source="Source B")
    group_id = await world.group("Story", tag, [grouped, other])
    standalone = await world.entry(tag)
    await world.entry(tag)
    muted = await world.link_entity(grouped, "Any Muted Person")
    await world.link_entity(standalone, "Any Muted Person")

    assert await select_item_ids_with_entities([muted], db_session) == {
        group_id,
        standalone,
    }
    assert await select_item_ids_with_entities([], db_session) == set()
