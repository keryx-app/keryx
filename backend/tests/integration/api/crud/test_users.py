"""Integration tests for `select_user_news_sources`,
`select_news_sources_by_ids`, and `update_user_news_sources`
(api/crud/users.py).

These run against a real Postgres instance (see tests/integration/conftest.py
for connection settings and cleanup, and tests/integration/api/conftest.py
for the persisted `test_user` fixture) so the many-to-many replace behavior
on `User.news_sources` is exercised against the real `selected_news_sources`
table, rather than assumed via a mock.
"""

from sqlalchemy import select

from api.crud.news import NewsSourceItem, insert_news_source
from api.crud.tags import TagWithCategoryItem, select_tag_category_by_name
from api.crud.users import (
    select_news_sources_by_ids,
    select_tags_by_ids,
    select_user_news_sources,
    select_user_tags,
    update_user_news_sources,
    update_user_tags,
)
from api.services.tags import register_tag, register_tag_category
from infrastructure.models.news import FeedType
from infrastructure.models.user import selected_news_sources, selected_tags


async def create_news_source(
    db_session, name="Reuters", feed_url="https://example.com/reuters.xml"
) -> NewsSourceItem:
    return await insert_news_source(name, feed_url, FeedType.RSS, db_session)


async def fetch_selected_news_source_ids(db_session, user_id) -> set[str]:
    result = await db_session.execute(
        select(selected_news_sources.c.news_source_id).where(
            selected_news_sources.c.user_id == user_id
        )
    )
    return {row[0] for row in result}


async def test_select_news_sources_by_ids_returns_matching_rows_only(db_session):
    reuters = await create_news_source(db_session)
    await create_news_source(
        db_session, name="AP", feed_url="https://example.com/ap.xml"
    )

    sources = await select_news_sources_by_ids([reuters.id], db_session)

    assert [source.id for source in sources] == [reuters.id]
    assert sources[0].name == "Reuters"


async def test_select_news_sources_by_ids_ignores_unknown_ids(db_session):
    reuters = await create_news_source(db_session)

    sources = await select_news_sources_by_ids(
        [reuters.id, "does-not-exist"], db_session
    )

    assert [source.id for source in sources] == [reuters.id]


async def test_select_news_sources_by_ids_with_no_matches_returns_empty_list(
    db_session,
):
    sources = await select_news_sources_by_ids(["does-not-exist"], db_session)

    assert sources == []


async def test_select_user_news_sources_returns_empty_list_when_no_subscriptions(
    db_session, test_user
):
    sources = await select_user_news_sources(test_user.id, db_session)

    assert sources == []


async def test_select_user_news_sources_returns_subscribed_sources(
    db_session, test_user
):
    reuters = await create_news_source(db_session)
    news_sources = await select_news_sources_by_ids([reuters.id], db_session)
    await update_user_news_sources(test_user.id, news_sources, db_session)

    sources = await select_user_news_sources(test_user.id, db_session)

    assert sources == [reuters]


async def test_update_user_news_sources_persists_relationship_and_returns_sources(
    db_session, test_user
):
    reuters = await create_news_source(db_session)
    ap = await create_news_source(
        db_session, name="AP", feed_url="https://example.com/ap.xml"
    )
    news_sources = await select_news_sources_by_ids([reuters.id, ap.id], db_session)

    result = await update_user_news_sources(test_user.id, news_sources, db_session)

    assert all(isinstance(source, NewsSourceItem) for source in result)
    assert {source.id for source in result} == {reuters.id, ap.id}
    assert await fetch_selected_news_source_ids(db_session, test_user.id) == {
        reuters.id,
        ap.id,
    }


async def test_update_user_news_sources_replaces_previous_selection(
    db_session, test_user
):
    reuters = await create_news_source(db_session)
    ap = await create_news_source(
        db_session, name="AP", feed_url="https://example.com/ap.xml"
    )
    reuters_only = await select_news_sources_by_ids([reuters.id], db_session)
    await update_user_news_sources(test_user.id, reuters_only, db_session)

    ap_only = await select_news_sources_by_ids([ap.id], db_session)
    result = await update_user_news_sources(test_user.id, ap_only, db_session)

    assert {source.id for source in result} == {ap.id}
    assert await fetch_selected_news_source_ids(db_session, test_user.id) == {ap.id}


async def test_update_user_news_sources_with_empty_list_clears_selection(
    db_session, test_user
):
    reuters = await create_news_source(db_session)
    news_sources = await select_news_sources_by_ids([reuters.id], db_session)
    await update_user_news_sources(test_user.id, news_sources, db_session)

    result = await update_user_news_sources(test_user.id, [], db_session)

    assert result == []
    assert await fetch_selected_news_source_ids(db_session, test_user.id) == set()


async def create_tag(db_session, title="Football", category_name="Sports"):
    """Reuses `category_name`'s category if one was already registered in
    this test -- `TagCategory.name` is unique, so a test that creates two
    tags under the same default category (e.g. "Sports") would otherwise
    hit `DuplicateTagCategoryNameError` on the second call."""
    category = await select_tag_category_by_name(category_name, db_session)
    if category is None:
        category = await register_tag_category(category_name, db_session)
    return await register_tag(title, category.id, db_session)


async def fetch_selected_tag_ids(db_session, user_id) -> set[str]:
    result = await db_session.execute(
        select(selected_tags.c.tag_id).where(selected_tags.c.user_id == user_id)
    )
    return {row[0] for row in result}


async def test_select_tags_by_ids_returns_matching_rows_only(db_session):
    football = await create_tag(db_session)
    await create_tag(db_session, title="Basketball", category_name="Sports")

    tags = await select_tags_by_ids([football.id], db_session)

    assert [tag.id for tag in tags] == [football.id]
    assert tags[0].title == "Football"


async def test_select_tags_by_ids_ignores_unknown_ids(db_session):
    football = await create_tag(db_session)

    tags = await select_tags_by_ids([football.id, "does-not-exist"], db_session)

    assert [tag.id for tag in tags] == [football.id]


async def test_select_tags_by_ids_with_no_matches_returns_empty_list(db_session):
    tags = await select_tags_by_ids(["does-not-exist"], db_session)

    assert tags == []


async def test_select_user_tags_returns_empty_list_when_no_selection(
    db_session, test_user
):
    tags = await select_user_tags(test_user.id, db_session)

    assert tags == []


async def test_select_user_tags_returns_selected_tags_with_category(
    db_session, test_user
):
    football = await create_tag(db_session)
    tags = await select_tags_by_ids([football.id], db_session)
    await update_user_tags(test_user.id, tags, db_session)

    result = await select_user_tags(test_user.id, db_session)

    assert [tag.id for tag in result] == [football.id]
    assert result[0].title == "Football"
    assert result[0].category.name == "Sports"


async def test_update_user_tags_persists_relationship_and_returns_tags(
    db_session, test_user
):
    football = await create_tag(db_session)
    basketball = await create_tag(
        db_session, title="Basketball", category_name="Sports"
    )
    tags = await select_tags_by_ids([football.id, basketball.id], db_session)

    result = await update_user_tags(test_user.id, tags, db_session)

    assert all(isinstance(tag, TagWithCategoryItem) for tag in result)
    assert {tag.id for tag in result} == {football.id, basketball.id}
    assert await fetch_selected_tag_ids(db_session, test_user.id) == {
        football.id,
        basketball.id,
    }


async def test_update_user_tags_replaces_previous_selection(db_session, test_user):
    football = await create_tag(db_session)
    basketball = await create_tag(
        db_session, title="Basketball", category_name="Sports"
    )
    football_only = await select_tags_by_ids([football.id], db_session)
    await update_user_tags(test_user.id, football_only, db_session)

    basketball_only = await select_tags_by_ids([basketball.id], db_session)
    result = await update_user_tags(test_user.id, basketball_only, db_session)

    assert {tag.id for tag in result} == {basketball.id}
    assert await fetch_selected_tag_ids(db_session, test_user.id) == {basketball.id}


async def test_update_user_tags_with_empty_list_clears_selection(db_session, test_user):
    football = await create_tag(db_session)
    tags = await select_tags_by_ids([football.id], db_session)
    await update_user_tags(test_user.id, tags, db_session)

    result = await update_user_tags(test_user.id, [], db_session)

    assert result == []
    assert await fetch_selected_tag_ids(db_session, test_user.id) == set()
