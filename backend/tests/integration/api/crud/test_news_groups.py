"""Integration tests for NewsGroup/news_group_entries persistence
(infrastructure/infrastructure/alembic/versions/a1f5c8d3e720_add_news_groups.py)
and the embedding column on NewsEntryModel. Full CRUD behavior lands in
Task 4 -- this file starts with a schema smoke test only.
"""

from sqlalchemy import insert, select

from api.crud.news import NewsItem, insert_news_entries, insert_news_source
from api.crud.tags import insert_tag, insert_tag_category
from infrastructure.models.news import FeedType, NewsEntryModel, NewsGroup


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
