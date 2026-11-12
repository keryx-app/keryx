"""Integration tests for api/crud/briefing_articles.py."""

from api.crud.briefing_articles import select_story_articles, select_subject_regions
from infrastructure.models.news import RegionRole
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
    assert by_entry[a].group_title == "Election group"
    assert by_entry[a].source_name == "Source A"
    assert by_entry[a].is_paywalled is False
    assert by_entry[b].is_paywalled is True
    assert by_entry[b].tag_title == "Briefing Politics"
    assert by_entry[alone].item_id == alone
    assert by_entry[alone].group_title is None
    assert by_entry[alone].title == "Standalone"


async def test_select_story_articles_with_no_ids_returns_nothing(db_session):
    assert await select_story_articles([], db_session) == []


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
