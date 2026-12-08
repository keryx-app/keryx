"""Integration tests for api/domains/stories/crud/overview.py: the stories a
run's articles are in, their update counts, what the overview prompt sees,
and storing the TLDR. Real Postgres."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from api.domains.stories.crud.overview import (
    select_active_story_ids,
    select_overview_context,
    select_overview_states,
    select_story_ids_of_entries,
    update_story_overview,
)
from api.domains.stories.crud.updates import (
    insert_update_into_story,
    update_story_title,
)
from infrastructure.models.news import Story, StoryUpdate
from tests.integration.api.story_helpers import StoryWorld


async def _story_of(db, update_id) -> str:
    return await db.scalar(
        select(StoryUpdate.story_id).where(StoryUpdate.id == update_id)
    )


async def _three_update_story(world, tag):
    first = await world.group(
        "Board meets",
        tag,
        [await world.entry(tag, hours_old=50, title="Nvidia board meets")],
    )
    story_id = await _story_of(world.db, first)
    second_entry = await world.entry(tag, hours_old=20, title="Huang under pressure")
    await insert_update_into_story(story_id, "", tag, [second_entry], world.db)
    third_entry = await world.entry(tag, hours_old=2, title="Huang resigns")
    await insert_update_into_story(
        story_id, "Huang resigns as CEO", tag, [third_entry], world.db
    )
    return story_id, [second_entry, third_entry]


async def test_finds_the_stories_of_the_run_articles(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Overview Tag")
    story_id, entries = await _three_update_story(world, tag)
    alone = await world.entry(tag)

    found = await select_story_ids_of_entries([*entries, alone, "missing"], db_session)

    assert sorted(found) == sorted([story_id, alone])
    assert await select_story_ids_of_entries([], db_session) == []


async def test_counts_updates_and_reads_the_last_overview_count(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Overview Tag")
    story_id, _ = await _three_update_story(world, tag)
    alone = await world.entry(tag)
    await update_story_overview(story_id, "Old TLDR.", 2, db_session)

    states = await select_overview_states([story_id, alone, "missing"], db_session)

    by_id = {state.story_id: state for state in states}
    assert set(by_id) == {story_id, alone}
    assert (by_id[story_id].update_count, by_id[story_id].overview_update_count) == (
        3,
        2,
    )
    assert (by_id[alone].update_count, by_id[alone].overview_update_count) == (1, None)


async def test_context_lists_updates_oldest_first_with_titles_when_headless(
    db_session,
):
    world = StoryWorld(db_session)
    tag = await world.tag("Overview Tag")
    story_id, _ = await _three_update_story(world, tag)

    context = await select_overview_context(story_id, db_session)

    assert context.tldr is None and context.overview_update_count is None
    assert context.title_updated_at is None
    assert [(u.headline, u.article_titles) for u in context.updates] == [
        ("Board meets", []),
        ("", ["Huang under pressure"]),
        ("Huang resigns as CEO", []),
    ]
    assert await select_overview_context("missing", db_session) is None


async def test_stores_the_tldr_and_its_update_count(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Overview Tag")
    story_id, _ = await _three_update_story(world, tag)

    await update_story_overview(story_id, "Background. Now.", 3, db_session)

    db_session.expire_all()
    row = (
        await db_session.execute(
            select(Story.tldr, Story.overview_update_count).where(Story.id == story_id)
        )
    ).one()
    assert tuple(row) == ("Background. Now.", 3)


async def test_a_first_title_stamps_when_it_was_written(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Overview Tag")
    story_id, _ = await _three_update_story(world, tag)

    await update_story_title(story_id, "Nvidia boardroom fight", db_session)

    context = await select_overview_context(story_id, db_session)
    assert context.title == "Nvidia boardroom fight"
    assert datetime.now(UTC) - context.title_updated_at < timedelta(minutes=1)


async def test_stores_a_revised_title_with_the_tldr(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Overview Tag")
    story_id, _ = await _three_update_story(world, tag)
    await update_story_title(story_id, "Nvidia boardroom fight", db_session)
    await db_session.execute(
        Story.__table__.update()
        .where(Story.id == story_id)
        .values(title_updated_at=datetime.now(UTC) - timedelta(days=3))
    )
    await db_session.commit()

    await update_story_overview(
        story_id, "Background. Now.", 3, db_session, new_title="Huang leaves Nvidia"
    )

    context = await select_overview_context(story_id, db_session)
    assert (context.title, context.tldr) == ("Huang leaves Nvidia", "Background. Now.")
    assert datetime.now(UTC) - context.title_updated_at < timedelta(minutes=1)


async def test_storing_only_the_tldr_leaves_the_title(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Overview Tag")
    story_id, _ = await _three_update_story(world, tag)
    await update_story_title(story_id, "Nvidia boardroom fight", db_session)
    before = (await select_overview_context(story_id, db_session)).title_updated_at

    await update_story_overview(story_id, "Background. Now.", 3, db_session)

    context = await select_overview_context(story_id, db_session)
    assert context.title == "Nvidia boardroom fight"
    assert context.title_updated_at == before


async def test_selects_the_stories_active_since_a_time(db_session):
    world = StoryWorld(db_session)
    tag = await world.tag("Overview Tag")
    recent = await world.entry(tag, hours_old=2)
    old = await world.entry(tag, hours_old=24 * 20)

    found = await select_active_story_ids(
        datetime.now(UTC) - timedelta(days=14), db_session
    )

    assert recent in found
    assert old not in found
