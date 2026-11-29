"""Integration tests for api/domains/users/crud/subscriptions.py against the real test
DB. The `test_user` fixture (tests/integration/api/conftest.py) deletes
every user on teardown, which cascades to `subscriptions`."""

import uuid

from sqlalchemy import func, select

from api.domains.users.crud.subscriptions import (
    insert_subscription,
    select_subscription_by_user_id,
)
from infrastructure.models.subscription import Plan, Subscription


async def test_insert_then_select_returns_the_subscription(db_session, test_user):
    await insert_subscription(test_user.id, Plan.FREE, db_session)

    subscription = await select_subscription_by_user_id(test_user.id, db_session)

    assert subscription is not None
    assert subscription.user_id == test_user.id
    assert subscription.plan == Plan.FREE


async def test_insert_is_a_no_op_when_the_user_already_has_one(db_session, test_user):
    await insert_subscription(test_user.id, Plan.FREE, db_session)
    await insert_subscription(test_user.id, Plan.FREE, db_session)

    count = (
        await db_session.execute(
            select(func.count())
            .select_from(Subscription)
            .where(Subscription.user_id == test_user.id)
        )
    ).scalar_one()
    assert count == 1


async def test_select_returns_none_without_a_subscription(db_session):
    assert await select_subscription_by_user_id(uuid.uuid4(), db_session) is None
