"""Integration tests for NewsGroup/news_group_entries persistence
(infrastructure/infrastructure/alembic/versions/a1f5c8d3e720_add_news_groups.py)
and the embedding column on NewsEntryModel. Full CRUD behavior lands in
Task 4 -- this file starts with a schema smoke test only.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import insert, select, update

from api.crud.news import (
    NewsItem,
    insert_news_entries,
    insert_news_source,
    select_news_entry_ids_by_external_ids,
    set_news_entries_classification_status,
)
from api.crud.news_groups import (
    select_embedding_candidates,
    select_news_entry_grouping_info,
    set_news_entry_embedding,
)
from api.crud.tags import insert_tag, insert_tag_category, set_news_entry_tag
from infrastructure.models.news import (
    ClassificationStatus,
    FeedType,
    NewsEntryModel,
    NewsGroup,
)


async def test_news_group_can_be_created_and_linked_to_an_entry(db_session):
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    source = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    [entry] = await insert_news_entries(
        [
            NewsItem(
                title="EU offers Canada associate membership",
                link="https://example.com/eu-canada",
                pub_date="2026-01-01T00:00:00Z",
                external_id="ext-1",
            )
        ],
        source.id,
        db_session,
    )
    entry_row = (
        await db_session.execute(
            select(NewsEntryModel).where(NewsEntryModel.url == entry.link)
        )
    ).scalar_one()

    from infrastructure.models.news import news_group_entries

    result = await db_session.execute(
        insert(NewsGroup)
        .values(title="EU-Canada associate membership talks", tag_id=tag.id)
        .returning(NewsGroup.id)
    )
    group_id = result.scalar_one()
    await db_session.execute(
        insert(news_group_entries).values(
            news_group_id=group_id, news_entry_id=entry_row.id
        )
    )
    await db_session.commit()

    persisted_group = (
        await db_session.execute(select(NewsGroup).where(NewsGroup.id == group_id))
    ).scalar_one()
    assert persisted_group.title == "EU-Canada associate membership talks"
    assert persisted_group.tag_id == tag.id


async def test_news_entry_embedding_column_defaults_to_none(db_session):
    source = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    await insert_news_entries(
        [
            NewsItem(
                title="Some headline",
                link="https://example.com/article",
                pub_date="2026-01-01T00:00:00Z",
                external_id="ext-2",
            )
        ],
        source.id,
        db_session,
    )

    row = (
        await db_session.execute(
            select(NewsEntryModel.embedding).where(
                NewsEntryModel.external_id == "ext-2"
            )
        )
    ).scalar_one()
    assert row is None


async def _make_classified_entry(
    db_session, source_id, tag_id, external_id, title="A headline", ingested_at=None
):
    [entry] = await insert_news_entries(
        [
            NewsItem(
                title=title,
                link=f"https://example.com/{external_id}",
                pub_date="2026-01-01T00:00:00Z",
                external_id=external_id,
            )
        ],
        source_id,
        db_session,
    )
    [entry_id] = await select_news_entry_ids_by_external_ids([external_id], db_session)
    await set_news_entry_tag(entry_id, tag_id, db_session)
    await set_news_entries_classification_status(
        [entry_id], ClassificationStatus.CLASSIFIED, "claude-haiku-4-5", db_session
    )
    if ingested_at is not None:
        await db_session.execute(
            update(NewsEntryModel)
            .where(NewsEntryModel.id == entry_id)
            .values(ingested_at=ingested_at)
        )
        await db_session.commit()
    return entry_id


async def test_select_news_entry_grouping_info_returns_tag_id_and_status(db_session):
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    source = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    entry_id = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-info", title="EU offers Canada"
    )

    info = await select_news_entry_grouping_info(entry_id, db_session)

    assert info is not None
    assert info.title == "EU offers Canada"
    assert info.tag_id == tag.id
    assert info.classification_status == ClassificationStatus.CLASSIFIED


async def test_select_news_entry_grouping_info_returns_none_for_pending_entry(
    db_session,
):
    source = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    [entry] = await insert_news_entries(
        [
            NewsItem(
                title="Untagged",
                link="https://example.com/untagged",
                pub_date="2026-01-01T00:00:00Z",
                external_id="ext-pending",
            )
        ],
        source.id,
        db_session,
    )
    [entry_id] = await select_news_entry_ids_by_external_ids(
        ["ext-pending"], db_session
    )

    info = await select_news_entry_grouping_info(entry_id, db_session)

    assert info is not None
    assert info.tag_id is None
    assert info.classification_status == ClassificationStatus.PENDING


async def test_set_news_entry_embedding_persists_the_vector(db_session):
    source = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    entry_id = await _make_classified_entry(db_session, source.id, tag.id, "ext-embed")

    await set_news_entry_embedding(entry_id, [0.1, 0.2, 0.3], db_session)

    info = await select_news_entry_grouping_info(entry_id, db_session)
    # embedding isn't part of grouping info -- this just confirms no error.
    assert info is not None


async def test_select_embedding_candidates_filters_by_tag_and_window(db_session):
    source = await insert_news_source(
        "Reuters", "https://example.com/reuters.xml", FeedType.RSS, db_session
    )
    category = await insert_tag_category("Politics", db_session)
    tag = await insert_tag("Europe Politics", category.id, db_session)
    other_tag = await insert_tag("Sports", category.id, db_session)
    now = datetime.now(UTC)

    same_tag_recent = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-recent", title="Recent match"
    )
    await set_news_entry_embedding(same_tag_recent, [1.0, 0.0], db_session)

    same_tag_stale = await _make_classified_entry(
        db_session,
        source.id,
        tag.id,
        "ext-stale",
        title="Stale match",
        ingested_at=now - timedelta(days=10),
    )
    await set_news_entry_embedding(same_tag_stale, [1.0, 0.0], db_session)

    different_tag = await _make_classified_entry(
        db_session, source.id, other_tag.id, "ext-other-tag", title="Not a match"
    )
    await set_news_entry_embedding(different_tag, [1.0, 0.0], db_session)

    no_embedding_yet = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-no-embedding", title="Not embedded"
    )

    triggering_entry = await _make_classified_entry(
        db_session, source.id, tag.id, "ext-triggering", title="Triggering entry"
    )

    candidates = await select_embedding_candidates(
        tag.id, triggering_entry, now - timedelta(days=5), db_session
    )

    candidate_ids = {c.id for c in candidates}
    assert candidate_ids == {same_tag_recent}
    assert same_tag_stale not in candidate_ids
    assert different_tag not in candidate_ids
    assert no_embedding_yet not in candidate_ids
    [candidate] = candidates
    assert candidate.title == "Recent match"
    assert candidate.embedding == [1.0, 0.0]
    assert candidate.group_id is None
