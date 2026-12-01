"""Integration tests for `select_user_feed_settings` and
`update_user_feed_settings` (api/domains/users/crud/feed_settings.py),
against the real `users` table."""

from api.domains.users.crud.feed_settings import (
    select_user_feed_settings,
    update_user_feed_settings,
)
from api.domains.users.types import FeedSettingsItem


async def test_a_new_user_does_not_hide_paywalled(db_session, test_user):
    settings = await select_user_feed_settings(test_user.id, db_session)

    assert settings == FeedSettingsItem(hide_paywalled=False)


async def test_update_saves_and_returns_the_new_settings(db_session, test_user):
    updated = await update_user_feed_settings(test_user.id, True, db_session)

    assert updated == FeedSettingsItem(hide_paywalled=True)
    assert await select_user_feed_settings(
        test_user.id, db_session
    ) == FeedSettingsItem(hide_paywalled=True)


async def test_update_can_turn_it_back_off(db_session, test_user):
    await update_user_feed_settings(test_user.id, True, db_session)

    updated = await update_user_feed_settings(test_user.id, False, db_session)

    assert updated == FeedSettingsItem(hide_paywalled=False)
