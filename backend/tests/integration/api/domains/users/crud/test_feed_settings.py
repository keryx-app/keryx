"""Integration tests for `select_user_feed_settings` and
`update_user_feed_settings` (api/domains/users/crud/feed_settings.py),
against the real `users` table."""

from api.domains.users.crud.feed_settings import (
    select_user_feed_settings,
    update_user_feed_settings,
)
from api.domains.users.types import FeedSettingsItem


async def test_a_new_user_sees_paywalled_and_breaking_news(db_session, test_user):
    settings = await select_user_feed_settings(test_user.id, db_session)

    assert settings == FeedSettingsItem(
        hide_paywalled=False, include_breaking_news=True
    )


async def test_update_saves_and_returns_the_new_settings(db_session, test_user):
    updated = await update_user_feed_settings(
        test_user.id, db_session, hide_paywalled=True
    )

    assert updated == FeedSettingsItem(hide_paywalled=True, include_breaking_news=True)
    assert await select_user_feed_settings(test_user.id, db_session) == updated


async def test_update_changes_only_the_settings_it_is_given(db_session, test_user):
    await update_user_feed_settings(test_user.id, db_session, hide_paywalled=True)

    updated = await update_user_feed_settings(
        test_user.id, db_session, include_breaking_news=False
    )

    assert updated == FeedSettingsItem(hide_paywalled=True, include_breaking_news=False)


async def test_update_with_nothing_to_change_returns_the_current_settings(
    db_session, test_user
):
    assert await update_user_feed_settings(
        test_user.id, db_session
    ) == FeedSettingsItem(hide_paywalled=False, include_breaking_news=True)
