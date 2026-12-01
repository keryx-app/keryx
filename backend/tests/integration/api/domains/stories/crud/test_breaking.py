"""Integration tests for api/domains/stories/crud/breaking.py: which updates
wait for a breaking verdict, what Claude sees for each, storing verdicts,
and the actively-breaking SQL condition. Real Postgres."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from api.domains.stories.crud.breaking import (
    build_actively_breaking_condition,
    select_actively_breaking_update_ids,
    select_breaking_candidates,
    update_breaking_verdicts,
)
from api.domains.stories.crud.updates import insert_update_into_story
from infrastructure.models.news import NewsEntryModel, StoryUpdate
from tests.integration.api.story_helpers import StoryWorld

DAY = timedelta(hours=24)


async def _update_of(db, entry_id) -> str:
    return await db.scalar(
        select(NewsEntryModel.story_update_id).where(NewsEntryModel.id == entry_id)
    )


async def _story_of(db, update_id) -> str:
    return await db.scalar(
        select(StoryUpdate.story_id).where(StoryUpdate.id == update_id)
    )


async def _row(db, update_id):
    db.expire_all()
    return (
        await db.execute(
            select(StoryUpdate.is_breaking, StoryUpdate.breaking_checked_at).where(
                StoryUpdate.id == update_id
            )
        )
    ).one()


async def test_a_new_update_is_not_breaking_and_waits_for_a_verdict(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Breaking Tag")
    update_id = await _update_of(
        db_session, await world.entry(tag, title="Quake hits Turkey")
    )

    is_breaking, checked_at = await _row(db_session, update_id)
    candidates = await select_breaking_candidates(
        datetime.now(UTC) - DAY, 50, db_session
    )

    assert (is_breaking, checked_at) == (False, None)
    [found] = [c for c in candidates if c.id == update_id]
    assert found.article_titles == ["Quake hits Turkey"]
    assert found.earlier_headlines == []
    assert found.story_title is None


async def test_old_and_already_judged_updates_are_not_candidates(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Breaking Tag")
    old = await _update_of(db_session, await world.entry(tag, hours_old=30))
    judged = await _update_of(db_session, await world.entry(tag))
    await update_breaking_verdicts({judged: False}, datetime.now(UTC), db_session)

    candidates = await select_breaking_candidates(
        datetime.now(UTC) - DAY, 50, db_session
    )

    ids = {c.id for c in candidates}
    assert old not in ids
    assert judged not in ids


async def test_a_new_development_sees_the_story_and_its_earlier_updates(
    db_session,
):
    world = StoryWorld(db_session)
    tag = await world.tag("Breaking Tag")
    first = await world.group(
        "Russian strikes on Kyiv",
        tag,
        [await world.entry(tag, hours_old=10, title="Strikes on Kyiv")],
    )
    story_id = await _story_of(db_session, first)
    await db_session.execute(
        update(StoryUpdate)
        .where(StoryUpdate.id == first)
        .values(breaking_checked_at=datetime.now(UTC))
    )
    await db_session.commit()
    newer_entry = await world.entry(tag, hours_old=1, title="Ceasefire signed")
    newer = await insert_update_into_story(
        story_id, "Ceasefire signed in Istanbul", tag, [newer_entry], db_session
    )

    candidates = await select_breaking_candidates(
        datetime.now(UTC) - DAY, 50, db_session
    )

    [found] = [c for c in candidates if c.id == newer]
    assert found.headline == "Ceasefire signed in Istanbul"
    assert found.article_titles == ["Ceasefire signed"]
    assert found.earlier_headlines == ["Russian strikes on Kyiv"]


async def test_candidates_are_newest_first_and_capped(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Breaking Tag")
    older = await _update_of(db_session, await world.entry(tag, hours_old=3))
    newer = await _update_of(db_session, await world.entry(tag, hours_old=1))

    candidates = await select_breaking_candidates(
        datetime.now(UTC) - timedelta(hours=4), 1, db_session
    )

    assert [c.id for c in candidates] == [newer]
    assert older != newer


async def test_verdicts_are_stored_with_when_they_were_judged(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Breaking Tag")
    yes = await _update_of(db_session, await world.entry(tag))
    no = await _update_of(db_session, await world.entry(tag))
    at = datetime.now(UTC)

    await update_breaking_verdicts({yes: True, no: False}, at, db_session)

    assert await _row(db_session, yes) == (True, at)
    assert await _row(db_session, no) == (False, at)


async def test_the_condition_matches_breaking_updates_under_a_day_old(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Breaking Tag")
    fresh = await _update_of(db_session, await world.entry(tag, hours_old=2))
    stale = await _update_of(db_session, await world.entry(tag, hours_old=30))
    quiet = await _update_of(db_session, await world.entry(tag, hours_old=2))
    now = datetime.now(UTC)
    await update_breaking_verdicts(
        {fresh: True, stale: True, quiet: False}, now, db_session
    )

    matched = set(
        (
            await db_session.execute(
                select(StoryUpdate.id).where(
                    StoryUpdate.id.in_([fresh, stale, quiet]),
                    build_actively_breaking_condition(now),
                )
            )
        )
        .scalars()
        .all()
    )

    assert matched == {fresh}


async def test_select_actively_breaking_update_ids(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Breaking Tag")
    fresh = await _update_of(db_session, await world.entry(tag, hours_old=2))
    stale = await _update_of(db_session, await world.entry(tag, hours_old=30))
    quiet = await _update_of(db_session, await world.entry(tag, hours_old=2))
    now = datetime.now(UTC)
    await update_breaking_verdicts(
        {fresh: True, stale: True, quiet: False}, now, db_session
    )

    found = await select_actively_breaking_update_ids(
        [fresh, stale, quiet, "missing"], now, db_session
    )

    assert found == {fresh}
    assert await select_actively_breaking_update_ids([], now, db_session) == set()
