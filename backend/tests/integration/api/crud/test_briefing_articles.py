"""Integration tests for api/crud/briefing_articles.py."""

from sqlalchemy import insert

from api.crud.briefing_articles import select_story_articles, select_subject_regions
from infrastructure.models.news import RegionRole, news_entry_tags
from tests.integration.api.briefing_helpers import BriefingWorld


async def test_select_story_articles_returns_every_article_of_each_story(db_session):
    world = BriefingWorld(db_session)
    politics = await world.tag("Briefing Politics")
    a = await world.entry(politics, source="Source A", title="Article A")
    b = await world.entry(
        politics, source="Paywalled B", title="Article B", paywalled=True
    )
    group = await world.group("Election group", politics, [a, b])
    alone = await world.entry(politics, source="Source A", title="Standalone")
    await world.entry(politics, source="Source A", title="Not asked for")

    rows = await select_story_articles([group, alone], db_session)

    by_entry = {row.entry_id: row for row in rows}
    assert set(by_entry) == {a, b, alone}
    assert by_entry[a].item_id == group
    assert by_entry[a].headline == "Election group"
    assert by_entry[a].source_name == "Source A"
    assert by_entry[a].is_paywalled is False
    assert by_entry[b].is_paywalled is True
    assert by_entry[b].tag_title == "Briefing Politics"
    assert by_entry[alone].item_id == alone
    assert by_entry[alone].headline is None
    assert by_entry[alone].title == "Standalone"


async def test_select_story_articles_with_no_ids_returns_nothing(db_session):
    assert await select_story_articles([], db_session) == []


async def test_select_story_articles_ignores_a_grouped_articles_own_entry_id(
    db_session,
):
    world = BriefingWorld(db_session)
    politics = await world.tag("Briefing Politics")
    a = await world.entry(politics)
    b = await world.entry(politics)
    await world.group("Election group", politics, [a, b])

    assert await select_story_articles([a], db_session) == []


async def test_select_story_articles_reports_the_updates_tag_not_the_entrys(
    db_session,
):
    world = BriefingWorld(db_session)
    politics = await world.tag("Briefing Politics")
    sport = await world.tag("Briefing Sport")
    a = await world.entry(sport)
    group = await world.group("Election group", politics, [a])

    [row] = await select_story_articles([group], db_session)

    assert row.entry_id == a
    assert row.tag_id == politics
    assert row.tag_title == "Briefing Politics"


async def test_select_story_articles_lists_a_multi_tag_article_once_with_its_update_tag(
    db_session,
):
    world = BriefingWorld(db_session)
    first = await world.tag("Briefing Politics")
    second = await world.tag("Briefing Sport")
    entry = await world.entry(first)
    await db_session.execute(
        insert(news_entry_tags).values(news_entry_id=entry, tag_id=second)
    )
    await db_session.commit()

    rows = await select_story_articles([entry], db_session)

    assert [r.entry_id for r in rows] == [entry]
    assert rows[0].tag_id == first


async def test_select_subject_regions_returns_only_subject_regions(db_session):
    world = BriefingWorld(db_session)
    politics = await world.tag("Briefing Politics")
    entry = await world.entry(politics)
    greece = await world.region("Greece")
    france = await world.region("France")
    await world.link_region(entry, greece, RegionRole.SUBJECT)
    await world.link_region(entry, france, RegionRole.MENTIONED)

    regions = await select_subject_regions([entry], db_session)

    assert [(r.id, r.name) for r in regions[entry]] == [(greece, "Greece")]
