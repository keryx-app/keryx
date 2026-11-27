"""Integration tests for api/services/briefings.py: drafts and current
briefings rebuilt from real candidates and preferences."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from api.crud.bookmarks import insert_bookmark
from api.crud.briefings import lock_or_create_draft
from api.crud.entity_preferences import upsert_entity_preference
from api.crud.stories import insert_missing_story_updates
from api.crud.user_feed import count_user_feed_items_excluding
from api.crud.users import replace_user_tag_preferences
from api.database import SessionLocal
from api.services.briefings import (
    BriefingNotFoundError,
    get_current_briefing,
    open_briefing,
    rebuild_briefing_draft,
    rebuild_current_briefing,
    refresh_rankings_after_settings_change,
)
from api.services.news import refresh_feed_cache_for_user
from infrastructure.models.briefing import (
    BriefingTier,
    UserBriefing,
    UserBriefingItem,
)
from infrastructure.models.user import EntityRule, TagPreference, User
from tests.integration.api.briefing_helpers import BriefingWorld, candidate_row


async def briefings_of(db, user_id) -> list[UserBriefing]:
    # populate_existing: always reload from the database, never trust a
    # stale object in this long-lived test session's identity map.
    result = await db.execute(
        select(UserBriefing)
        .where(UserBriefing.user_id == user_id)
        .order_by(UserBriefing.computed_at)
        .execution_options(populate_existing=True)
    )
    return list(result.scalars().all())


async def tiers_of(db, briefing_id) -> dict[str, BriefingTier]:
    result = await db.execute(
        select(UserBriefingItem.candidate_id, UserBriefingItem.tier).where(
            UserBriefingItem.briefing_id == briefing_id
        )
    )
    return dict(result.all())


async def mark_opened(db, briefing_id, opened_at) -> None:
    await db.execute(
        update(UserBriefing)
        .where(UserBriefing.id == briefing_id)
        .values(opened_at=opened_at)
    )
    await db.commit()


@pytest.fixture
async def news(db_session, test_user):
    """Politics (priority for the reader) and Weather, with one standalone
    story each: a big Politics story and a big Weather story."""
    world = BriefingWorld(db_session)
    politics = await world.tag("Briefing Politics")
    weather = await world.tag("Briefing Weather")
    await replace_user_tag_preferences(
        test_user.id, {politics: TagPreference.PRIORITY}, db_session
    )
    pol = await world.entry(politics, source="Source A")
    storm = await world.entry(weather, source="Source B")
    await world.candidates(
        [
            candidate_row(pol, politics, publishers=3, importance=1.0),
            candidate_row(storm, weather, publishers=3, importance=0.8),
        ]
    )
    return {
        "world": world,
        "politics": politics,
        "weather": weather,
        "pol": pol,
        "storm": storm,
    }


async def test_a_first_draft_picks_tiers_for_the_reader(db_session, test_user, news):
    now = datetime.now(UTC)

    await rebuild_briefing_draft(test_user.id, db_session, now)

    [draft] = await briefings_of(db_session, test_user.id)
    assert draft.opened_at is None
    assert draft.window_start == now - timedelta(hours=24)
    assert draft.window_end == now
    assert await tiers_of(db_session, draft.id) == {
        news["pol"]: BriefingTier.LEAD,
        news["storm"]: BriefingTier.WORLD,
    }
    lead = (
        await db_session.execute(
            select(UserBriefingItem).where(
                UserBriefingItem.briefing_id == draft.id,
                UserBriefingItem.candidate_id == news["pol"],
            )
        )
    ).scalar_one()
    assert lead.why == "Matched: Briefing Politics (Priority)."
    assert lead.matched == {
        "tags": ["Briefing Politics"],
        "regions": [],
        "entities": [],
    }
    assert lead.is_new is True
    assert lead.position == 1


async def test_rebuilding_replaces_the_draft_in_place(db_session, test_user, news):
    await rebuild_briefing_draft(test_user.id, db_session)
    [first] = await briefings_of(db_session, test_user.id)
    extra = await news["world"].entry(news["politics"], source="Source C")
    await news["world"].candidates(
        [
            candidate_row(news["pol"], news["politics"], publishers=3, importance=1.0),
            candidate_row(extra, news["politics"], publishers=1, importance=0.5),
        ]
    )

    await rebuild_briefing_draft(test_user.id, db_session)

    [same] = await briefings_of(db_session, test_user.id)
    assert same.id == first.id
    assert set(await tiers_of(db_session, same.id)) == {news["pol"], extra}


async def test_a_rebuild_never_touches_an_opened_briefing(db_session, test_user, news):
    await rebuild_briefing_draft(test_user.id, db_session)
    [opened] = await briefings_of(db_session, test_user.id)
    opened_at = datetime.now(UTC) - timedelta(minutes=5)
    await mark_opened(db_session, opened.id, opened_at)
    before = await tiers_of(db_session, opened.id)
    # Same stories, still active after the open (inside the new window),
    # with unchanged publisher counts.
    await news["world"].candidates(
        [
            candidate_row(
                news["pol"],
                news["politics"],
                publishers=3,
                importance=1.0,
                latest_hours=0,
            ),
            candidate_row(
                news["storm"],
                news["weather"],
                publishers=3,
                importance=0.8,
                latest_hours=0,
            ),
        ]
    )

    await rebuild_briefing_draft(test_user.id, db_session)

    briefings = await briefings_of(db_session, test_user.id)
    assert len(briefings) == 2
    draft = next(b for b in briefings if b.opened_at is None)
    assert draft.window_start == opened_at
    assert await tiers_of(db_session, opened.id) == before
    # Both stories were shown in the opened briefing and haven't doubled.
    assert await tiers_of(db_session, draft.id) == {}


async def test_a_shown_story_returns_only_with_a_new_update(
    db_session, test_user, news
):
    await rebuild_briefing_draft(test_user.id, db_session)
    [opened] = await briefings_of(db_session, test_user.id)
    await mark_opened(db_session, opened.id, datetime.now(UTC) - timedelta(minutes=5))
    # Politics gets a new update in the same story; Weather only gets more
    # outlets on the update the reader already saw.
    pol_update = await news["world"].entry(news["politics"], source="Source C")
    await news["world"].candidates(
        [
            candidate_row(
                news["pol"],
                news["politics"],
                publishers=20,
                importance=1.0,
                latest_hours=0,
            ),
            candidate_row(
                pol_update,
                news["politics"],
                story_id=news["pol"],
                publishers=1,
                importance=0.6,
                latest_hours=0,
            ),
            candidate_row(
                news["storm"],
                news["weather"],
                publishers=10,
                importance=1.0,
                latest_hours=0,
            ),
        ]
    )

    await rebuild_briefing_draft(test_user.id, db_session)

    draft = next(
        b for b in await briefings_of(db_session, test_user.id) if b.opened_at is None
    )
    assert set(await tiers_of(db_session, draft.id)) == {pol_update}


async def test_muted_tags_are_left_out(db_session, test_user, news):
    await replace_user_tag_preferences(
        test_user.id, {news["weather"]: TagPreference.MUTED}, db_session
    )

    await rebuild_briefing_draft(test_user.id, db_session)

    [draft] = await briefings_of(db_session, test_user.id)
    assert news["storm"] not in await tiers_of(db_session, draft.id)


async def items_of(db, briefing_id) -> dict[str, UserBriefingItem]:
    result = await db.execute(
        select(UserBriefingItem)
        .where(UserBriefingItem.briefing_id == briefing_id)
        .execution_options(populate_existing=True)
    )
    return {item.candidate_id: item for item in result.scalars().all()}


async def test_stories_with_a_muted_entity_are_left_out(db_session, test_user, news):
    entity = await news["world"].link_entity(news["storm"], "Storm Agnes")
    await upsert_entity_preference(test_user.id, entity, EntityRule.MUTE, db_session)

    await rebuild_briefing_draft(test_user.id, db_session)

    [draft] = await briefings_of(db_session, test_user.id)
    assert news["storm"] not in await tiers_of(db_session, draft.id)
    assert news["pol"] in await tiers_of(db_session, draft.id)


async def test_a_followed_entity_explains_the_match(db_session, test_user, news):
    entity = await news["world"].link_entity(news["storm"], "Storm Agnes")
    await upsert_entity_preference(test_user.id, entity, EntityRule.FOLLOW, db_session)

    await rebuild_briefing_draft(test_user.id, db_session)

    [draft] = await briefings_of(db_session, test_user.id)
    storm = (await items_of(db_session, draft.id))[news["storm"]]
    assert storm.matched == {"tags": [], "regions": [], "entities": ["Storm Agnes"]}
    assert storm.why == "Matched: you follow Storm Agnes."


async def test_a_less_entity_never_says_you_follow(db_session, test_user, news):
    entity = await news["world"].link_entity(news["storm"], "Storm Agnes")
    await upsert_entity_preference(test_user.id, entity, EntityRule.LESS, db_session)

    await rebuild_briefing_draft(test_user.id, db_session)

    [draft] = await briefings_of(db_session, test_user.id)
    storm = (await items_of(db_session, draft.id))[news["storm"]]
    assert storm.matched["entities"] == []
    assert "you follow" not in (storm.why or "")


async def test_rebuild_current_keeps_its_window_and_applies_new_settings(
    db_session, test_user, news
):
    await rebuild_briefing_draft(test_user.id, db_session)
    [current] = await briefings_of(db_session, test_user.id)
    current_id = current.id
    window = (current.window_start, current.window_end)
    computed_before = current.computed_at
    opened_at = datetime.now(UTC) - timedelta(minutes=5)
    await mark_opened(db_session, current_id, opened_at)
    await replace_user_tag_preferences(
        test_user.id, {news["politics"]: TagPreference.MUTED}, db_session
    )

    await rebuild_current_briefing(test_user.id, db_session)

    [refreshed] = await briefings_of(db_session, test_user.id)
    assert refreshed.id == current_id
    assert refreshed.opened_at == opened_at
    assert (refreshed.window_start, refreshed.window_end) == window
    assert refreshed.computed_at > computed_before
    assert set(await tiers_of(db_session, current_id)) == {news["storm"]}


async def test_rebuild_current_does_nothing_without_an_opened_briefing(
    db_session, test_user, news
):
    await rebuild_current_briefing(test_user.id, db_session)

    assert await briefings_of(db_session, test_user.id) == []


async def test_the_draft_stays_locked_while_a_rebuild_holds_it(
    db_session, test_user, news
):
    now = datetime.now(UTC)
    # Commit the draft first: a row inserted in the still-open transaction
    # would be invisible to the other session, so nothing could conflict.
    await lock_or_create_draft(test_user.id, now, db_session)
    await db_session.commit()
    draft = await lock_or_create_draft(test_user.id, now, db_session)
    try:
        async with SessionLocal() as other:
            with pytest.raises(DBAPIError):
                await other.execute(
                    select(UserBriefing)
                    .where(UserBriefing.id == draft.id)
                    .with_for_update(nowait=True)
                )
    finally:
        await db_session.rollback()


async def test_an_earlier_opened_briefing_still_excludes_its_stories_from_the_current(
    db_session, test_user, news
):
    # Briefing A shows both stories; B is opened later and shows a new
    # Politics update; rebuilding B must still leave out Weather's update,
    # which A showed.
    await rebuild_briefing_draft(test_user.id, db_session)
    [first] = await briefings_of(db_session, test_user.id)
    first_opened = datetime.now(UTC) - timedelta(hours=2)
    await mark_opened(db_session, first.id, first_opened)
    pol_update = await news["world"].entry(news["politics"], source="Source C")
    await news["world"].candidates(
        [
            candidate_row(
                pol_update,
                news["politics"],
                story_id=news["pol"],
                publishers=2,
                importance=1.0,
                latest_hours=0,
            ),
            candidate_row(
                news["storm"],
                news["weather"],
                publishers=6,
                importance=0.8,
                latest_hours=0,
            ),
        ]
    )
    await rebuild_briefing_draft(test_user.id, db_session)
    second = next(
        b for b in await briefings_of(db_session, test_user.id) if b.opened_at is None
    )
    second_id = second.id
    await mark_opened(db_session, second_id, datetime.now(UTC) - timedelta(hours=1))
    assert set(await tiers_of(db_session, second_id)) == {pol_update}

    await rebuild_current_briefing(test_user.id, db_session)

    assert set(await tiers_of(db_session, second_id)) == {pol_update}
    assert news["storm"] not in await tiers_of(db_session, second_id)


async def test_a_story_the_settings_change_puts_in_the_current_stays_out_of_the_draft(
    db_session, test_user, news
):
    await rebuild_briefing_draft(test_user.id, db_session)
    [opened] = await briefings_of(db_session, test_user.id)
    opened_id = opened.id
    await mark_opened(db_session, opened_id, datetime.now(UTC) - timedelta(minutes=5))
    # Weather was muted, so the opened briefing's story set had it out; lifting
    # the mute makes the rebuilt current show it.
    await replace_user_tag_preferences(
        test_user.id, {news["weather"]: TagPreference.MUTED}, db_session
    )
    await rebuild_current_briefing(test_user.id, db_session)
    assert news["storm"] not in await tiers_of(db_session, opened_id)
    await replace_user_tag_preferences(test_user.id, {}, db_session)
    # Keep both stories active inside the draft window too.
    await news["world"].candidates(
        [
            candidate_row(
                news["pol"],
                news["politics"],
                publishers=3,
                importance=1.0,
                latest_hours=0,
            ),
            candidate_row(
                news["storm"],
                news["weather"],
                publishers=3,
                importance=0.8,
                latest_hours=0,
            ),
        ]
    )

    await refresh_rankings_after_settings_change(test_user.id, db_session)

    briefings = await briefings_of(db_session, test_user.id)
    draft = next(b for b in briefings if b.opened_at is None)
    assert news["storm"] in await tiers_of(db_session, opened_id)
    assert news["storm"] not in await tiers_of(db_session, draft.id)


async def test_a_new_reader_gets_a_draft_built_in_the_request(
    db_session, test_user, news
):
    current = await get_current_briefing(test_user.id, db_session)

    assert current is not None
    assert current.briefing.opened_at is None
    # Only 2 items, but there is no current briefing to fall back to.
    assert [item.candidate_id for item in current.items] == [news["pol"], news["storm"]]
    assert current.new_count == 0
    lead = current.items[0]
    assert lead.headline == "A headline"
    assert lead.publishers == ["Source A"]
    assert lead.publisher_count == 1
    assert lead.representative_entry_id == news["pol"]
    assert lead.new_article_count is None


async def test_a_fresh_draft_is_not_rebuilt(db_session, test_user, news):
    first = await get_current_briefing(test_user.id, db_session)

    again = await get_current_briefing(test_user.id, db_session)

    assert again.briefing.id == first.briefing.id
    assert again.briefing.computed_at == first.briefing.computed_at


async def test_a_stale_draft_is_rebuilt_after_a_new_ingest_run(
    db_session, test_user, news
):
    first = await get_current_briefing(test_user.id, db_session)
    world = news["world"]
    extra = await world.entry(news["politics"], source="Source C")
    await world.candidates(
        [
            candidate_row(news["pol"], news["politics"], publishers=3, importance=1.0),
            candidate_row(news["storm"], news["weather"], publishers=3, importance=0.8),
            candidate_row(extra, news["politics"], publishers=1, importance=0.5),
        ]
    )

    again = await get_current_briefing(test_user.id, db_session)

    assert again.briefing.id == first.briefing.id
    assert extra in {item.candidate_id for item in again.items}


async def test_after_opening_the_current_briefing_comes_back_with_new_count(
    db_session, test_user, news
):
    three_hours_ago = datetime.now(UTC) - timedelta(hours=3)
    draft = await get_current_briefing(test_user.id, db_session)
    await open_briefing(test_user.id, draft.briefing.id, db_session, three_hours_ago)

    nothing_new = await get_current_briefing(test_user.id, db_session)

    assert nothing_new.briefing.id == draft.briefing.id
    assert nothing_new.new_count == 0

    world = news["world"]
    extra = await world.entry(news["politics"], source="Source C")
    await world.candidates(
        [
            candidate_row(news["pol"], news["politics"], publishers=3, importance=1.0),
            candidate_row(news["storm"], news["weather"], publishers=3, importance=0.8),
            candidate_row(extra, news["politics"], publishers=1, importance=0.5),
        ]
    )

    one_new = await get_current_briefing(test_user.id, db_session)

    assert one_new.briefing.id == draft.briefing.id
    assert one_new.new_count == 1


async def test_a_draft_with_three_items_replaces_the_current_one(
    db_session, test_user, news
):
    three_hours_ago = datetime.now(UTC) - timedelta(hours=3)
    first = await get_current_briefing(test_user.id, db_session)
    await open_briefing(test_user.id, first.briefing.id, db_session, three_hours_ago)
    world = news["world"]
    extras = [
        await world.entry(news["politics"], source=f"Source {name}")
        for name in ("C", "D", "E")
    ]
    await world.candidates(
        [
            candidate_row(news["pol"], news["politics"], publishers=3, importance=1.0),
            *[
                candidate_row(extra, news["politics"], publishers=1, importance=0.5)
                for extra in extras
            ],
        ]
    )

    current = await get_current_briefing(test_user.id, db_session)

    assert current.briefing.id != first.briefing.id
    assert current.briefing.opened_at is None
    assert current.new_count == 0
    assert {item.candidate_id for item in current.items} == set(extras)
    # The previous open is the reference for "N new articles".
    assert all(item.new_article_count == 1 for item in current.items)


async def test_the_item_bookmark_state_follows_the_representative_article(
    db_session, test_user, news
):
    await insert_bookmark(test_user.id, news["pol"], db_session)

    current = await get_current_briefing(test_user.id, db_session)

    by_id = {item.candidate_id: item for item in current.items}
    assert by_id[news["pol"]].bookmarked is True
    assert by_id[news["storm"]].bookmarked is False


async def test_remaining_count_is_feed_items_outside_the_briefing(
    db_session, test_user, news
):
    # A story that isn't a candidate is in All news but not in the briefing.
    await news["world"].entry(news["politics"], source="Source C")
    await insert_missing_story_updates(db_session)
    await refresh_feed_cache_for_user(test_user.id, db_session)

    current = await get_current_briefing(test_user.id, db_session)

    # Three stories in the feed; the briefing shows two, so one is left.
    assert await count_user_feed_items_excluding(test_user.id, [], db_session) == 3
    assert current.remaining_count == 1


async def test_open_sets_opened_at_once(db_session, test_user, news):
    draft = await get_current_briefing(test_user.id, db_session)
    first_open = datetime.now(UTC) - timedelta(minutes=5)

    opened = await open_briefing(
        test_user.id, draft.briefing.id, db_session, first_open
    )
    again = await open_briefing(test_user.id, draft.briefing.id, db_session)

    assert opened.opened_at == first_open
    assert again.opened_at == first_open


async def test_open_rejects_an_unknown_or_someone_elses_briefing(
    db_session, test_user, news
):
    user_id = test_user.id
    draft = await get_current_briefing(user_id, db_session)
    other = User(email="other@example.com", hashed_password="x", is_active=True)
    db_session.add(other)
    await db_session.commit()
    # The service rolls back on rejection, which expires ORM objects.
    other_id = other.id

    with pytest.raises(BriefingNotFoundError):
        await open_briefing(other_id, draft.briefing.id, db_session)
    with pytest.raises(BriefingNotFoundError):
        await open_briefing(user_id, "no-such-briefing", db_session)

    [still_draft] = await briefings_of(db_session, user_id)
    assert still_draft.opened_at is None


async def _fail_rebuild(*args, **kwargs):
    raise RuntimeError("boom")


async def test_a_failed_rebuild_falls_back_to_the_current_briefing(
    db_session, test_user, news, monkeypatch, caplog
):
    user_id = test_user.id
    draft = await get_current_briefing(user_id, db_session)
    await open_briefing(user_id, draft.briefing.id, db_session)
    monkeypatch.setattr("api.services.briefings.rebuild_briefing_draft", _fail_rebuild)

    with caplog.at_level(logging.ERROR):
        current = await get_current_briefing(user_id, db_session)

    assert current is not None
    assert current.briefing.id == draft.briefing.id
    assert "Failed to rebuild the briefing draft" in caplog.text


async def test_a_new_reader_whose_rebuild_fails_gets_no_briefing(
    db_session, test_user, news, monkeypatch
):
    monkeypatch.setattr("api.services.briefings.rebuild_briefing_draft", _fail_rebuild)

    assert await get_current_briefing(test_user.id, db_session) is None


async def test_open_waits_for_the_draft_row_lock(db_session, test_user, news):
    user_id = test_user.id
    now = datetime.now(UTC)
    await lock_or_create_draft(user_id, now, db_session)
    await db_session.commit()
    draft = await lock_or_create_draft(user_id, now, db_session)  # holds the lock
    draft_id = draft.id

    async def open_in_other_session():
        async with SessionLocal() as other:
            return await open_briefing(user_id, draft_id, other)

    task = asyncio.create_task(open_in_other_session())
    try:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 5
        waiting = 0
        while not waiting and loop.time() < deadline:
            async with SessionLocal() as probe:
                waiting = (
                    await probe.execute(
                        text(
                            "SELECT count(*) FROM pg_stat_activity "
                            "WHERE wait_event_type = 'Lock' "
                            "AND datname = current_database()"
                        )
                    )
                ).scalar_one()
            await asyncio.sleep(0.05)
        assert waiting, "open_briefing never waited on the draft lock"
        assert not task.done()
    finally:
        await db_session.rollback()

    opened = await asyncio.wait_for(task, timeout=5)
    assert opened.opened_at is not None


async def test_new_article_count_is_measured_from_the_previous_open(
    db_session, test_user, news
):
    first = await get_current_briefing(test_user.id, db_session)
    await open_briefing(
        test_user.id,
        first.briefing.id,
        db_session,
        datetime.now(UTC) - timedelta(hours=5),
    )
    world = news["world"]
    extras = [
        await world.entry(news["politics"], source=f"Source {name}", hours_old=4)
        for name in ("C", "D", "E")
    ]
    await world.candidates(
        [
            candidate_row(news["pol"], news["politics"], publishers=3, importance=1.0),
            *[
                candidate_row(extra, news["politics"], publishers=1, importance=0.5)
                for extra in extras
            ],
        ]
    )
    second = await get_current_briefing(test_user.id, db_session)
    assert second.briefing.id != first.briefing.id
    await open_briefing(
        test_user.id,
        second.briefing.id,
        db_session,
        datetime.now(UTC) - timedelta(hours=2),
    )

    current = await get_current_briefing(test_user.id, db_session)

    assert current.briefing.id == second.briefing.id
    assert {item.candidate_id for item in current.items} == set(extras)
    # Articles are 4 h old: after the previous open (5 h ago), before this
    # briefing's own open (2 h ago). Only the previous open counts.
    assert all(item.new_article_count == 1 for item in current.items)
