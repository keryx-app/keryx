"""Integration tests for the Tag/TagCategory crud functions (api/crud/tags.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup) so the round trip through the real
`tag_categories`, `tags`, and `news_entry_tags` tables -- including foreign
key and unique constraints -- is exercised for real, rather than assumed via
a mock.
"""

from sqlalchemy import select

from api.crud.news import NewsItem, insert_news_entries
from api.crud.tags import (
    TagCategoryItem,
    TagItem,
    TagWithCategoryItem,
    delete_tag,
    delete_tag_category,
    insert_tag,
    insert_tag_category,
    select_tag_by_id,
    select_tag_by_title,
    select_tag_categories,
    select_tag_category_by_id,
    select_tag_category_by_name,
    select_tags,
    select_tags_by_category_id,
    select_tags_with_category,
    set_news_entry_tag,
    update_tag,
    update_tag_category,
)
from infrastructure.models.news import (
    FeedType,
    NewsEntryModel,
    NewsSource,
    Tag,
    TagCategory,
    news_entry_tags,
)


async def fetch_all_categories(db_session) -> list[TagCategory]:
    result = await db_session.execute(select(TagCategory))
    return list(result.scalars().all())


async def test_insert_tag_category_persists_row_and_returns_it(db_session):
    created = await insert_tag_category("Sports", db_session)

    assert isinstance(created, TagCategoryItem)
    assert created.name == "Sports"
    assert created.id

    rows = await fetch_all_categories(db_session)
    assert len(rows) == 1
    assert rows[0].id == created.id
    assert rows[0].name == "Sports"


async def test_select_tag_categories_returns_all_inserted_categories(db_session):
    sports = await insert_tag_category("Sports", db_session)
    politics = await insert_tag_category("Politics", db_session)

    categories = await select_tag_categories(db_session)

    assert {category.id for category in categories} == {sports.id, politics.id}


async def test_select_tag_categories_with_no_rows_returns_empty_list(db_session):
    assert await select_tag_categories(db_session) == []


async def test_select_tag_category_by_id_returns_matching_category(db_session):
    sports = await insert_tag_category("Sports", db_session)

    found = await select_tag_category_by_id(sports.id, db_session)

    assert found == sports


async def test_select_tag_category_by_id_returns_none_when_missing(db_session):
    assert await select_tag_category_by_id("does-not-exist", db_session) is None


async def test_select_tag_category_by_name_returns_matching_category(db_session):
    sports = await insert_tag_category("Sports", db_session)

    found = await select_tag_category_by_name("Sports", db_session)

    assert found == sports


async def test_select_tag_category_by_name_returns_none_when_missing(db_session):
    assert await select_tag_category_by_name("Sports", db_session) is None


async def test_update_tag_category_persists_new_name_and_returns_it(db_session):
    sports = await insert_tag_category("Sports", db_session)

    updated = await update_tag_category(sports.id, "Athletics", db_session)

    assert updated.id == sports.id
    assert updated.name == "Athletics"
    found = await select_tag_category_by_id(sports.id, db_session)
    assert found.name == "Athletics"


async def test_delete_tag_category_removes_row(db_session):
    sports = await insert_tag_category("Sports", db_session)

    await delete_tag_category(sports.id, db_session)

    assert await fetch_all_categories(db_session) == []


async def fetch_all_tags(db_session) -> list[Tag]:
    result = await db_session.execute(select(Tag))
    return list(result.scalars().all())


async def fetch_all_associations(db_session) -> list[tuple[str, str]]:
    result = await db_session.execute(select(news_entry_tags))
    return list(result.all())


async def test_insert_tag_persists_row_and_returns_it(db_session):
    category = await insert_tag_category("Sports", db_session)

    created = await insert_tag("Football", category.id, db_session)

    assert isinstance(created, TagItem)
    assert created.title == "Football"
    assert created.category_id == category.id
    assert created.id

    rows = await fetch_all_tags(db_session)
    assert len(rows) == 1
    assert rows[0].id == created.id
    assert rows[0].title == "Football"
    assert rows[0].category_id == category.id


async def test_select_tags_returns_all_inserted_tags(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)
    basketball = await insert_tag("Basketball", category.id, db_session)

    tags = await select_tags(db_session)

    assert {tag.id for tag in tags} == {football.id, basketball.id}


async def test_select_tags_with_no_rows_returns_empty_list(db_session):
    assert await select_tags(db_session) == []


async def test_select_tag_by_id_returns_matching_tag(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)

    found = await select_tag_by_id(football.id, db_session)

    assert found == football


async def test_select_tag_by_id_returns_none_when_missing(db_session):
    assert await select_tag_by_id("does-not-exist", db_session) is None


async def test_select_tag_by_title_returns_matching_tag(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)

    found = await select_tag_by_title("Football", db_session)

    assert found == football


async def test_select_tag_by_title_returns_none_when_missing(db_session):
    assert await select_tag_by_title("Football", db_session) is None


async def test_update_tag_persists_new_title_and_category_and_returns_it(db_session):
    sports = await insert_tag_category("Sports", db_session)
    politics = await insert_tag_category("Politics", db_session)
    football = await insert_tag("Football", sports.id, db_session)

    updated = await update_tag(football.id, "Soccer", politics.id, db_session)

    assert updated.id == football.id
    assert updated.title == "Soccer"
    assert updated.category_id == politics.id
    found = await select_tag_by_id(football.id, db_session)
    assert found.title == "Soccer"
    assert found.category_id == politics.id


async def test_select_tags_by_category_id_returns_only_matching_tags(db_session):
    sports = await insert_tag_category("Sports", db_session)
    politics = await insert_tag_category("Politics", db_session)
    football = await insert_tag("Football", sports.id, db_session)
    await insert_tag("Elections", politics.id, db_session)

    tags = await select_tags_by_category_id(sports.id, db_session)

    assert [tag.id for tag in tags] == [football.id]


async def test_delete_tag_removes_row(db_session):
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)

    await delete_tag(football.id, db_session)

    assert await fetch_all_tags(db_session) == []


async def test_delete_tag_removes_its_news_entry_associations_only(db_session):
    """Deleting a tag must clear its news_entry_tags rows first (the FK has
    no ON DELETE clause, so a bare `DELETE FROM tags` would otherwise fail
    with a foreign key violation whenever the tag is still applied to a news
    entry) -- and must not touch the news entry itself."""
    news_source = NewsSource(
        name="Reuters",
        feed_url="https://example.com/reuters.xml",
        feed_type=FeedType.RSS,
    )
    db_session.add(news_source)
    await db_session.commit()
    await db_session.refresh(news_source)

    await insert_news_entries(
        [
            NewsItem(
                title="Match report",
                link="https://example.com/reuters/1",
                pub_date="2026-01-01T00:00:00Z",
                external_id="ext-1",
            )
        ],
        news_source.id,
        db_session,
    )
    news_entry_row = (
        await db_session.execute(
            select(NewsEntryModel).where(NewsEntryModel.external_id == "ext-1")
        )
    ).scalar_one()

    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)
    await db_session.execute(
        news_entry_tags.insert().values(
            news_entry_id=news_entry_row.id, tag_id=football.id
        )
    )
    await db_session.commit()

    await delete_tag(football.id, db_session)

    assert await fetch_all_tags(db_session) == []
    assert await fetch_all_associations(db_session) == []
    remaining_entry = (
        await db_session.execute(
            select(NewsEntryModel).where(NewsEntryModel.id == news_entry_row.id)
        )
    ).scalar_one()
    assert remaining_entry.id == news_entry_row.id


async def _create_news_entry_row(db_session, external_id: str) -> NewsEntryModel:
    news_source = NewsSource(
        name="Reuters",
        feed_url="https://example.com/reuters.xml",
        feed_type=FeedType.RSS,
    )
    db_session.add(news_source)
    await db_session.commit()
    await db_session.refresh(news_source)

    await insert_news_entries(
        [
            NewsItem(
                title="Match report",
                link=f"https://example.com/reuters/{external_id}",
                pub_date="2026-01-01T00:00:00Z",
                external_id=external_id,
            )
        ],
        news_source.id,
        db_session,
    )
    return (
        await db_session.execute(
            select(NewsEntryModel).where(NewsEntryModel.external_id == external_id)
        )
    ).scalar_one()


async def test_set_news_entry_tag_creates_association(db_session):
    entry = await _create_news_entry_row(db_session, "ext-1")
    category = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", category.id, db_session)

    await set_news_entry_tag(entry.id, football.id, db_session)

    rows = (await db_session.execute(select(news_entry_tags))).fetchall()
    assert [(row.news_entry_id, row.tag_id) for row in rows] == [
        (entry.id, football.id)
    ]


async def test_set_news_entry_tag_replaces_existing_tag(db_session):
    entry = await _create_news_entry_row(db_session, "ext-1")
    sports = await insert_tag_category("Sports", db_session)
    football = await insert_tag("Football", sports.id, db_session)
    politics = await insert_tag_category("Politics", db_session)
    elections = await insert_tag("Elections", politics.id, db_session)
    await set_news_entry_tag(entry.id, football.id, db_session)

    await set_news_entry_tag(entry.id, elections.id, db_session)

    rows = (await db_session.execute(select(news_entry_tags))).fetchall()
    assert [(row.news_entry_id, row.tag_id) for row in rows] == [
        (entry.id, elections.id)
    ]


async def test_select_tags_with_category_returns_all_tags_with_category_eager_loaded(
    db_session,
):
    sports = await insert_tag_category("Sports", db_session)
    politics = await insert_tag_category("Politics", db_session)
    football = await insert_tag("Football", sports.id, db_session)
    elections = await insert_tag("Elections", politics.id, db_session)

    tags = await select_tags_with_category(db_session)

    assert all(isinstance(tag, TagWithCategoryItem) for tag in tags)
    assert {tag.id for tag in tags} == {football.id, elections.id}
    by_id = {tag.id: tag for tag in tags}
    assert by_id[football.id].title == "Football"
    assert by_id[football.id].category == sports
    assert by_id[elections.id].title == "Elections"
    assert by_id[elections.id].category == politics


async def test_select_tags_with_category_returns_empty_list_when_no_tags_exist(
    db_session,
):
    assert await select_tags_with_category(db_session) == []
