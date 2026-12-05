"""Integration tests for stories, story updates and the grouping data
access in api/domains/stories/crud/."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from api.domains.news.crud.entries import (
    insert_news_entries,
    select_news_entry_ids_by_external_ids,
    set_news_entries_classification_status,
)
from api.domains.news.crud.entry_tags import set_news_entry_tag
from api.domains.news.crud.feeds import insert_news_feed, insert_news_source
from api.domains.news.types import NewsItem
from api.domains.stories.crud.assignment import (
    select_stories_to_assign,
    select_stories_to_resplit,
    select_story_assignment_context,
    select_story_entry_dates,
    select_story_update_article_titles,
    select_story_update_id_by_headline,
)
from api.domains.stories.crud.grouping import (
    select_embedding_texts,
    select_grouping_pool,
    select_latest_story_update,
    select_news_entry_grouping_info,
    select_stories_of_entries,
    select_story_entry_ids,
    select_unembedded_entry_ids,
    set_news_entry_embedding,
)
from api.domains.stories.crud.updates import (
    add_entries_to_story_update,
    delete_stories_by_tag_id,
    insert_missing_story_updates,
    insert_story_update,
    insert_update_into_story,
    merge_stories,
    reassign_story_tag,
    update_story_title,
    update_story_update_headline,
    upsert_standalone_story_update,
)
from api.domains.stories.crud.views import (
    select_story_ids_of_updates,
    select_story_overviews,
    select_story_page,
)
from api.domains.taxonomy.crud.tags import insert_tag, insert_tag_category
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


async def test_merge_stories_moves_updates_and_keeps_their_ids(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3, 4])
    surviving = await insert_story_update("A", tag_id, entry_ids[:2], db_session)
    absorbed = await insert_story_update("B", tag_id, entry_ids[2:], db_session)

    await merge_stories(surviving, [absorbed], db_session)

    assert await _update_ids(db_session, entry_ids) == [surviving] * 2 + [absorbed] * 2
    assert await _story_ids(db_session) == {surviving}
    assert (await _update(db_session, absorbed)).story_id == surviving
    story = (
        await db_session.execute(select(Story).where(Story.id == surviving))
    ).scalar_one()
    assert story.last_activity_at == datetime(2026, 11, 4, tzinfo=UTC)


async def test_select_latest_story_update_picks_the_most_recent(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 8, 9])
    older = await insert_story_update("Old", tag_id, entry_ids[:2], db_session)
    newer = await insert_story_update("New", tag_id, entry_ids[2:], db_session)
    await merge_stories(older, [newer], db_session)

    latest = await select_latest_story_update(older, db_session)

    assert (latest.id, latest.headline, latest.article_count) == (newer, "New", 2)


async def test_select_stories_of_entries_counts_articles_per_story(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3, 4])
    shared = await insert_story_update("Talks", tag_id, entry_ids[:3], db_session)
    await upsert_standalone_story_update(entry_ids[3], tag_id, db_session)

    stories = await select_stories_of_entries(
        [entry_ids[0], entry_ids[1], entry_ids[3], "unknown"], db_session
    )

    by_id = {story.id: story for story in stories}
    assert set(by_id) == {shared, entry_ids[3]}
    assert by_id[shared].article_count == 3
    assert by_id[shared].matched_entry_ids == sorted(entry_ids[:2])
    assert by_id[entry_ids[3]].article_count == 1
    assert await select_stories_of_entries([], db_session) == []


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


async def test_select_news_entry_grouping_info_reports_tag_and_status(db_session):
    tag_id, [entry_id] = await _seed_entries(db_session, [1])

    info = await select_news_entry_grouping_info(entry_id, db_session)

    assert info.id == entry_id
    assert info.tag_id == tag_id
    assert info.classification_status == ClassificationStatus.PENDING
    assert info.summary is None
    assert await select_news_entry_grouping_info("missing", db_session) is None


async def test_select_news_entry_grouping_info_carries_the_summary(db_session):
    _, [entry_id] = await _seed_entries(db_session, [1])
    await db_session.execute(
        update(NewsEntryModel)
        .where(NewsEntryModel.id == entry_id)
        .values(summary="The pilot was rescued.")
    )
    await db_session.commit()

    info = await select_news_entry_grouping_info(entry_id, db_session)

    assert info.summary == "The pilot was rescued."


async def test_grouping_pool_holds_recent_embedded_articles_of_any_tag(
    db_session,
):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3])
    other_tag_id, [other_entry] = await _seed_entries(db_session, [5], "Other")
    for entry_id, tag in [
        *((e, tag_id) for e in entry_ids),
        (other_entry, other_tag_id),
    ]:
        await upsert_standalone_story_update(entry_id, tag, db_session)
        await set_news_entry_embedding(entry_id, [1.0, 0.0], db_session)
    await db_session.execute(
        NewsEntryModel.__table__.update()
        .where(NewsEntryModel.id == entry_ids[1])
        .values(embedding=None)
    )
    await db_session.execute(
        NewsEntryModel.__table__.update()
        .where(NewsEntryModel.id == entry_ids[2])
        .values(ingested_at=datetime.now(UTC) - timedelta(days=30))
    )
    await db_session.commit()

    pool = await select_grouping_pool(
        datetime.now(UTC) - timedelta(days=14), db_session
    )

    assert {entry.id for entry in pool} == {entry_ids[0], other_entry}


async def test_unembedded_entries_are_recent_classified_articles_in_a_story(
    db_session,
):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3, 4, 5, 6])
    missed, older_missed, embedded, pending, old, no_story = entry_ids
    for entry_id in [missed, older_missed, embedded, pending, old]:
        await upsert_standalone_story_update(entry_id, tag_id, db_session)
    await set_news_entries_classification_status(
        [missed, older_missed, embedded, old, no_story],
        ClassificationStatus.CLASSIFIED,
        "test-model",
        db_session,
    )
    await set_news_entry_embedding(embedded, [1.0, 0.0], db_session)
    now = datetime.now(UTC)
    for entry_id, ingested_at in [
        (missed, now - timedelta(hours=1)),
        (older_missed, now - timedelta(days=2)),
        (old, now - timedelta(days=30)),
    ]:
        await db_session.execute(
            NewsEntryModel.__table__.update()
            .where(NewsEntryModel.id == entry_id)
            .values(ingested_at=ingested_at)
        )
    await db_session.commit()

    entry_ids = await select_unembedded_entry_ids(now - timedelta(days=14), db_session)

    assert entry_ids == [older_missed, missed]


async def test_story_entries_are_recent_classified_articles_in_a_story(
    db_session,
):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3, 4, 5])
    recent, older, embedded, old, no_story = entry_ids
    for entry_id in [recent, older, embedded, old]:
        await upsert_standalone_story_update(entry_id, tag_id, db_session)
    await set_news_entries_classification_status(
        entry_ids, ClassificationStatus.CLASSIFIED, "test-model", db_session
    )
    await set_news_entry_embedding(embedded, [1.0, 0.0], db_session)
    now = datetime.now(UTC)
    for entry_id, ingested_at in [
        (recent, now - timedelta(hours=1)),
        (older, now - timedelta(days=2)),
        (embedded, now - timedelta(days=3)),
        (old, now - timedelta(days=30)),
    ]:
        await db_session.execute(
            NewsEntryModel.__table__.update()
            .where(NewsEntryModel.id == entry_id)
            .values(ingested_at=ingested_at)
        )
    await db_session.commit()

    entry_ids = await select_story_entry_ids(now - timedelta(days=14), db_session)

    assert entry_ids == [embedded, older, recent]


async def test_select_embedding_texts_keeps_the_given_order(db_session):
    _, [first, second] = await _seed_entries(db_session, [1, 2])
    await db_session.execute(
        NewsEntryModel.__table__.update()
        .where(NewsEntryModel.id == second)
        .values(summary="A summary.")
    )
    await db_session.commit()

    texts = await select_embedding_texts([second, "missing", first], db_session)

    assert [(t.id, t.summary) for t in texts] == [(second, "A summary."), (first, None)]


async def test_select_stories_to_assign_needs_earlier_articles(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3, 4, 5])
    mixed = await insert_story_update("Old and new", tag_id, entry_ids[:2], db_session)
    only_new = await insert_story_update("All new", tag_id, entry_ids[2:4], db_session)
    await upsert_standalone_story_update(entry_ids[4], tag_id, db_session)

    stories = await select_stories_to_assign(
        [entry_ids[1], entry_ids[2], entry_ids[3], entry_ids[4]], db_session
    )

    assert stories == {mixed: [entry_ids[1]]}
    assert only_new not in stories
    assert await select_stories_to_assign([], db_session) == {}


async def test_assignment_context_separates_earlier_updates_from_new_articles(
    db_session,
):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 6, 7])
    first = await insert_story_update("Resigns", tag_id, entry_ids[:2], db_session)
    second = await insert_story_update("Reacts", tag_id, entry_ids[2:], db_session)
    await merge_stories(first, [second], db_session)

    context = await select_story_assignment_context(first, [entry_ids[3]], db_session)

    assert context.story_id == first
    assert [u.id for u in context.updates] == [first, second]
    assert context.updates[0].article_titles == [
        "Article from day 2",
        "Article from day 1",
    ]
    assert context.updates[1].article_titles == ["Article from day 6"]
    assert context.updates[1].latest_entry_at == datetime(2026, 11, 6, tzinfo=UTC)
    [new_article] = context.articles
    assert new_article.id == entry_ids[3]
    assert new_article.story_update_id == second
    assert new_article.tag_id == tag_id
    assert new_article.source_name == "Europe Politics source"
    assert await select_story_assignment_context("gone", [], db_session) is None


async def test_insert_update_into_story_and_title_it(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 9])
    story_id = await insert_story_update("Resigns", tag_id, entry_ids, db_session)

    new_id = await insert_update_into_story(
        story_id, "Rejoins", tag_id, [entry_ids[2]], db_session
    )
    await update_story_title(story_id, "Jensen Huang scandal", db_session)

    assert await _update_ids(db_session, entry_ids) == [story_id, story_id, new_id]
    new_update = await _update(db_session, new_id)
    assert (new_update.story_id, new_update.headline) == (story_id, "Rejoins")
    assert new_update.first_entry_at == datetime(2026, 11, 9, tzinfo=UTC)
    old_update = await _update(db_session, story_id)
    assert old_update.latest_entry_at == datetime(2026, 11, 2, tzinfo=UTC)
    story = (
        await db_session.execute(select(Story).where(Story.id == story_id))
    ).scalar_one()
    assert story.title == "Jensen Huang scandal"
    assert story.last_activity_at == datetime(2026, 11, 9, tzinfo=UTC)


async def test_select_stories_to_resplit_picks_recent_single_update_stories(
    db_session,
):
    tag_id, entry_ids = await _seed_entries(db_session, [10, 11, 12, 13, 14, 15])
    single = await insert_story_update("One", tag_id, entry_ids[:2], db_session)
    split = await insert_story_update("Two", tag_id, entry_ids[2:4], db_session)
    second = await insert_story_update("Three", tag_id, entry_ids[4:5], db_session)
    await merge_stories(split, [second], db_session)
    await upsert_standalone_story_update(entry_ids[5], tag_id, db_session)

    recent = await select_stories_to_resplit(
        datetime(2026, 11, 1, tzinfo=UTC), db_session
    )
    later = await select_stories_to_resplit(
        datetime(2026, 11, 12, tzinfo=UTC), db_session
    )

    assert recent == [single]
    assert later == []


async def test_select_story_entry_dates_lists_articles_oldest_first(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [12, 10, 11])
    story_id = await insert_story_update("S", tag_id, entry_ids, db_session)

    dates = await select_story_entry_dates(story_id, db_session)

    assert [d.id for d in dates] == [entry_ids[1], entry_ids[2], entry_ids[0]]


async def test_assignment_context_can_hide_articles_not_replayed_yet(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3])
    story_id = await insert_story_update("S", tag_id, entry_ids, db_session)

    context = await select_story_assignment_context(
        story_id, [entry_ids[1]], db_session, ignore_entry_ids=[entry_ids[2]]
    )

    [only_update] = context.updates
    assert only_update.article_titles == ["Article from day 1"]
    assert [a.id for a in context.articles] == [entry_ids[1]]


async def test_select_story_overviews_lists_each_storys_updates_oldest_first(
    db_session,
):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 6, 9])
    first = await insert_story_update("Resigns", tag_id, entry_ids[:2], db_session)
    second = await insert_story_update("Reacts", tag_id, entry_ids[2:3], db_session)
    await merge_stories(first, [second], db_session)
    await update_story_title(first, "Huang scandal", db_session)
    await upsert_standalone_story_update(entry_ids[3], tag_id, db_session)

    overviews = await select_story_overviews(
        [second, entry_ids[3], "unknown"], db_session
    )

    story = overviews[second]
    assert (story.story_id, story.title) == (first, "Huang scandal")
    assert [(u.id, u.headline) for u in story.updates] == [
        (first, "Resigns"),
        (second, "Reacts"),
    ]
    lone = overviews[entry_ids[3]]
    assert lone.title is None
    # An update without a headline falls back to its article's title.
    assert [u.headline for u in lone.updates] == ["Article from day 9"]
    assert "unknown" not in overviews
    assert await select_story_overviews([], db_session) == {}


async def test_select_story_page_lists_updates_oldest_first_with_articles(
    db_session,
):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 6])
    first = await insert_story_update("Resigns", tag_id, entry_ids[:2], db_session)
    second = await insert_story_update("Reacts", tag_id, entry_ids[2:], db_session)
    await merge_stories(first, [second], db_session)
    await update_story_title(first, "Huang scandal", db_session)

    page = await select_story_page(first, db_session)

    assert (page.id, page.title) == (first, "Huang scandal")
    assert [u.id for u in page.updates] == [first, second]
    assert [a.id for a in page.updates[0].articles] == [entry_ids[1], entry_ids[0]]
    assert page.updates[0].articles[0].publisher == "Europe Politics source"
    assert await select_story_page("missing", db_session) is None


async def test_select_story_ids_of_updates_groups_updates_by_story(db_session):
    tag_id, entry_ids = await _seed_entries(db_session, [1, 2, 3])
    first = await insert_story_update("A", tag_id, entry_ids[:1], db_session)
    second = await insert_story_update("B", tag_id, entry_ids[1:2], db_session)
    other = await insert_story_update("C", tag_id, entry_ids[2:], db_session)
    await merge_stories(first, [second], db_session)

    stories = await select_story_ids_of_updates(
        [first, second, other, "unknown"], db_session
    )

    assert stories == {first: sorted([first, second]), other: [other]}
    assert await select_story_ids_of_updates([], db_session) == {}
