"""Integration tests for stories, story updates and the grouping data
access in api/crud/stories.py."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_feed,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
)
from api.crud.stories import (
    add_entries_to_story_update,
    delete_stories_by_tag_id,
    insert_missing_story_updates,
    insert_story_update,
    merge_story_updates,
    reassign_story_tag,
    select_embedding_candidates,
    select_news_entry_grouping_info,
    select_oldest_story_update_id,
    select_story_update_article_titles,
    select_story_update_id_by_headline,
    select_story_updates_by_ids,
    set_news_entry_embedding,
    update_story_update_headline,
    upsert_standalone_story_update,
)
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from infrastructure.models.news import (
    ClassificationStatus,
    FeedType,
    NewsEntryModel,
    Story,
    StoryUpdate,
)


async def _seed_entries(db, days: list[int], tag_title: str = "Europe Politics"):
    """Inserts one tagged entry per day in `days` (published 2026-11-<day>)
    and returns `(tag_id, entry_ids)` in the same order."""
    category = await insert_tag_category(f"{tag_title} category", db)
    tag = await insert_tag(tag_title, category.id, db)
    source = await insert_news_source(f"{tag_title} source", False, db)
    feed = await insert_news_feed(
        f"{tag_title} feed", "https://example.com/feed.xml", FeedType.RSS, source.id, db
    )
    external_ids = [f"{tag_title}-{day}" for day in days]
    await insert_news_entries(
        [
            NewsItem(
                title=f"Article from day {day}",
                link=f"https://example.com/{tag_title}/{day}",
                pub_date=f"2026-11-{day:02d}T00:00:00Z",
                external_id=external_id,
            )
            for day, external_id in zip(days, external_ids, strict=True)
        ],
        feed.id,
        db,
    )
    entry_ids = []
    for external_id in external_ids:
        [entry_id] = await select_news_entry_ids_by_external_ids([external_id], db)
        await set_news_entry_tag(entry_id, tag.id, db)
        entry_ids.append(entry_id)
    return tag.id, entry_ids


async def _update_ids(db, entry_ids: list[str]) -> list[str | None]:
    rows = await db.execute(
        select(NewsEntryModel.id, NewsEntryModel.story_update_id).where(
            NewsEntryModel.id.in_(entry_ids)
        )
    )
    by_id = dict(rows.all())
    return [by_id[entry_id] for entry_id in entry_ids]


async def _story_ids(db) -> set[str]:
    return set((await db.execute(select(Story.id))).scalars().all())


async def _update(db, update_id: str) -> StoryUpdate:
    db.expire_all()
    return (
        await db.execute(select(StoryUpdate).where(StoryUpdate.id == update_id))
    ).scalar_one()


async def test_standalone_entry_becomes_a_story_with_one_update_sharing_its_id(
    db_session,
):
    tag_id, [entry_id] = await _seed_entries(db_session, [3])

    await upsert_standalone_story_update(entry_id, tag_id, db_session)

    update = await _update(db_session, entry_id)
    assert update.story_id == entry_id
    assert update.tag_id == tag_id
    assert update.headline is None
    assert update.first_entry_at == datetime(2026, 11, 3, tzinfo=UTC)
    assert await _story_ids(db_session) == {entry_id}
    assert await _update_ids(db_session, [entry_id]) == [entry_id]


async def test_standalone_upsert_leaves_an_entry_that_is_already_grouped(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2])
    group_id = await insert_story_update("Talks", tag_id, entry_ids, db_session)

    await upsert_standalone_story_update(entry_ids[0], tag_id, db_session)

    assert await _update_ids(db_session, entry_ids) == [group_id, group_id]
    assert await _story_ids(db_session) == {group_id}


async def test_insert_story_update_absorbs_the_articles_standalone_updates(
    db_session,
):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 4])
    for entry_id in entry_ids:
        await upsert_standalone_story_update(entry_id, tag_id, db_session)

    group_id = await insert_story_update("Talks", tag_id, entry_ids, db_session)

    assert group_id not in entry_ids
    assert await _update_ids(db_session, entry_ids) == [group_id, group_id]
    assert await _story_ids(db_session) == {group_id}
    update = await _update(db_session, group_id)
    assert update.story_id == group_id
    assert update.headline == "Talks"
    assert update.first_entry_at == datetime(2026, 11, 1, tzinfo=UTC)
    assert update.latest_entry_at == datetime(2026, 11, 4, tzinfo=UTC)
    story = (
        await db_session.execute(select(Story).where(Story.id == group_id))
    ).scalar_one()
    assert story.title is None
    assert story.last_activity_at == datetime(2026, 11, 4, tzinfo=UTC)


async def test_add_entries_to_story_update_moves_the_new_article(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 6])
    group_id = await insert_story_update("Talks", tag_id, entry_ids[:2], db_session)
    await upsert_standalone_story_update(entry_ids[2], tag_id, db_session)

    await add_entries_to_story_update(group_id, [entry_ids[2]], db_session)
    await add_entries_to_story_update(group_id, [entry_ids[2]], db_session)

    assert await _update_ids(db_session, entry_ids) == [group_id] * 3
    assert await _story_ids(db_session) == {group_id}
    update = await _update(db_session, group_id)
    assert update.latest_entry_at == datetime(2026, 11, 6, tzinfo=UTC)


async def test_merge_story_updates_removes_the_absorbed_story(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3, 4])
    surviving = await insert_story_update("A", tag_id, entry_ids[:2], db_session)
    absorbed = await insert_story_update("B", tag_id, entry_ids[2:], db_session)

    await merge_story_updates(surviving, [absorbed], db_session)

    assert await _update_ids(db_session, entry_ids) == [surviving] * 4
    assert await _story_ids(db_session) == {surviving}
    update = await _update(db_session, surviving)
    assert update.latest_entry_at == datetime(2026, 11, 4, tzinfo=UTC)


async def test_select_oldest_story_update_id_picks_the_earliest_created(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3, 4])
    older = await insert_story_update("A", tag_id, entry_ids[:2], db_session)
    newer = await insert_story_update("B", tag_id, entry_ids[2:], db_session)
    await db_session.execute(
        StoryUpdate.__table__.update()
        .where(StoryUpdate.id == newer)
        .values(created_at=datetime(2026, 12, 1, tzinfo=UTC))
    )
    await db_session.commit()

    assert await select_oldest_story_update_id([newer, older], db_session) == older


async def test_select_story_update_article_titles_and_headline_lookup(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2])
    update_id = await insert_story_update("Talks", tag_id, entry_ids, db_session)

    titles = await select_story_update_article_titles(update_id, db_session)

    assert sorted(titles) == ["Article from day 1", "Article from day 2"]
    assert await select_story_update_id_by_headline("Talks", db_session) == update_id
    assert await select_story_update_id_by_headline("Nope", db_session) is None


async def test_update_headline_changes_only_that_update(db_session):
    tag_id, [entry_id] = await _seed_entries(db_session, [1])
    await upsert_standalone_story_update(entry_id, tag_id, db_session)

    await update_story_update_headline(entry_id, "New headline", db_session)

    assert (await _update(db_session, entry_id)).headline == "New headline"


async def test_reassign_story_tag_moves_stories_and_updates(db_session):
    source_tag_id, [entry_id] = await _seed_entries(db_session, [1], "Source tag")
    target_tag_id, _ = await _seed_entries(db_session, [2], "Target tag")
    await upsert_standalone_story_update(entry_id, source_tag_id, db_session)

    await reassign_story_tag(source_tag_id, target_tag_id, db_session)

    assert (await _update(db_session, entry_id)).tag_id == target_tag_id
    story = (
        await db_session.execute(select(Story).where(Story.id == entry_id))
    ).scalar_one()
    assert story.tag_id == target_tag_id


async def test_delete_stories_by_tag_id_unlinks_their_entries(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3])
    await insert_story_update("Talks", tag_id, entry_ids[:2], db_session)
    await upsert_standalone_story_update(entry_ids[2], tag_id, db_session)

    deleted = await delete_stories_by_tag_id(tag_id, db_session)

    assert deleted == 2
    assert await _story_ids(db_session) == set()
    db_session.expire_all()
    assert await _update_ids(db_session, entry_ids) == [None, None, None]


async def test_insert_missing_story_updates_covers_tagged_entries_without_one(
    db_session,
):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3])
    group_id = await insert_story_update("Talks", tag_id, entry_ids[:2], db_session)

    await insert_missing_story_updates(db_session)
    await insert_missing_story_updates(db_session)

    assert await _update_ids(db_session, entry_ids) == [
        group_id,
        group_id,
        entry_ids[2],
    ]
    assert await _story_ids(db_session) == {group_id, entry_ids[2]}


async def test_select_story_updates_by_ids_loads_tag_and_articles(
    db_session, test_user
):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3])
    group_id = await insert_story_update("Talks", tag_id, entry_ids[:2], db_session)
    await insert_missing_story_updates(db_session)

    updates = await select_story_updates_by_ids(
        [group_id, entry_ids[2], "unknown"], test_user.id, db_session
    )

    by_id = {story_update.id: story_update for story_update in updates}
    assert set(by_id) == {group_id, entry_ids[2]}
    assert by_id[group_id].headline == "Talks"
    assert by_id[group_id].tag.id == tag_id
    assert {entry.id for entry in by_id[group_id].entries} == set(entry_ids[:2])
    assert by_id[entry_ids[2]].headline is None
    assert [entry.id for entry in by_id[entry_ids[2]].entries] == [entry_ids[2]]


async def test_select_story_updates_by_ids_returns_nothing_for_no_ids(
    db_session, test_user
):
    assert await select_story_updates_by_ids([], test_user.id, db_session) == []


async def test_select_news_entry_grouping_info_reports_tag_and_status(db_session):
    tag_id, [entry_id] = await _seed_entries(db_session, [1])

    info = await select_news_entry_grouping_info(entry_id, db_session)

    assert info.id == entry_id
    assert info.tag_id == tag_id
    assert info.classification_status == ClassificationStatus.PENDING
    assert await select_news_entry_grouping_info("missing", db_session) is None


async def test_embedding_candidates_report_shared_updates_only(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3, 4])
    other_tag_id, [other_entry] = await _seed_entries(db_session, [5], "Other")
    shared = await insert_story_update("Talks", tag_id, entry_ids[:2], db_session)
    await upsert_standalone_story_update(entry_ids[2], tag_id, db_session)
    for entry_id in [*entry_ids, other_entry]:
        await set_news_entry_embedding(entry_id, [1.0, 0.0], db_session)
    await db_session.execute(
        NewsEntryModel.__table__.update()
        .where(NewsEntryModel.id == entry_ids[3])
        .values(embedding=None)
    )
    await db_session.commit()
    since = datetime.now(UTC) - timedelta(days=1)

    candidates = await select_embedding_candidates(
        tag_id, entry_ids[0], since, db_session
    )

    by_id = {c.id: c.update_id for c in candidates}
    assert by_id == {entry_ids[1]: shared, entry_ids[2]: None}
