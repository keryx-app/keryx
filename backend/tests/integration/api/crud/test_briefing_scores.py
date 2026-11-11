"""Integration tests for the per-reader briefing scoring queries:
api/crud/briefing_scores.py, the positive-weight queries in
api/crud/news_scoring.py, and select_story_candidates."""

from sqlalchemy import insert

from api.crud.briefing_scores import (
    select_candidate_entry_affinities,
    select_entry_match_facts,
)
from api.crud.news_groups import create_news_group
from api.crud.news_scoring import (
    select_positive_entity_ids,
    select_positive_region_ids,
)
from api.crud.story_candidates import select_story_candidates
from api.crud.users import replace_user_tag_preferences
from api.crud.votes import upsert_vote
from infrastructure.models.news import RegionKind, RegionRole
from infrastructure.models.user import (
    RegionPreference,
    TagPreference,
    VoteType,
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


async def test_positive_regions_follow_the_region_weight_sign(db_session, test_user):
    world = BriefingWorld(db_session)
    tag = await world.tag("Politics")
    france = await world.region("Score France")
    germany = await world.region("Score Germany")
    italy = await world.region("Score Italy")
    spain = await world.region("Score Spain")
    poland = await world.region("Score Poland")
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
    # Italy: fewer (-0.5 * 5 = -2.5) but three subject upvotes (+3) -> +0.5.
    for _ in range(3):
        entry = await world.entry(tag)
        await world.link_region(entry, italy, RegionRole.SUBJECT)
        await upsert_vote(test_user.id, entry, VoteType.UPVOTE, db_session)
    # Spain: no preference, one downvote -> negative.
    entry = await world.entry(tag)
    await world.link_region(entry, spain, RegionRole.SUBJECT)
    await upsert_vote(test_user.id, entry, VoteType.DOWNVOTE, db_session)
    # Poland: an upvote where Poland was only mentioned counts for nothing.
    entry = await world.entry(tag)
    await world.link_region(entry, poland, RegionRole.MENTIONED)
    await upsert_vote(test_user.id, entry, VoteType.UPVOTE, db_session)

    positive = await select_positive_region_ids(test_user.id, db_session)

    assert positive == {france, italy}


async def test_positive_entities_have_a_positive_net_vote(db_session, test_user):
    world = BriefingWorld(db_session)
    tag = await world.tag("Politics")
    votes = {
        "NATO": [VoteType.UPVOTE, VoteType.UPVOTE, VoteType.DOWNVOTE],
        "EU": [VoteType.UPVOTE, VoteType.DOWNVOTE],
        "UN": [VoteType.DOWNVOTE],
    }
    ids = {}
    for name, vote_types in votes.items():
        for vote_type in vote_types:
            entry = await world.entry(tag)
            ids[name] = await world.link_entity(entry, name)
            await upsert_vote(test_user.id, entry, vote_type, db_session)

    positive = await select_positive_entity_ids(test_user.id, db_session)

    assert positive == {ids["NATO"]}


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
    voted = await world.entry(ai)
    await world.link_entity(voted, "Match NATO")
    await upsert_vote(test_user.id, voted, VoteType.UPVOTE, db_session)

    full = await world.entry(ai)
    await world.link_region(full, france, RegionRole.SUBJECT)
    await world.link_entity(full, "Match NATO")
    mentioned = await world.entry(ai)
    await world.link_region(mentioned, france, RegionRole.MENTIONED)

    facts = await select_entry_match_facts([full, mentioned], test_user.id, db_session)

    assert facts[full].tags == ["Match AI"]
    assert facts[full].regions == ["Match France"]
    assert facts[full].entities == ["Match NATO"]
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
