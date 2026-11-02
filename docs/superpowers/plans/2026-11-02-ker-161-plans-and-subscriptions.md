# KER-161 Plans and Subscriptions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every user belongs to a plan through a `subscriptions` row, and each plan's limits live in a code constant. This is the groundwork for KER-162, which caps summary generations per plan.

**Architecture:** A `Plan` StrEnum and a `Subscription` ORM model live in `infrastructure/models/subscription.py`. A hand-written Alembic migration creates the table and backfills a `free` row for every existing user. The plan-to-limits mapping (`PLAN_LIMITS`) and the `register_free_subscription` service live in `api/services/subscriptions.py`, on top of a new `api/crud/subscriptions.py`. New users get their row from `UserManager.on_after_register`, and seeded users get theirs from `scripts/seed_user.py`, because the seed script bypasses `on_after_register`.

**Tech Stack:** Python 3.12, FastAPI, async SQLAlchemy and asyncpg, Alembic, fastapi-users, pytest, uv.

**Linear:** [KER-161](https://linear.app/keryx-app/issue/KER-161/add-plans-and-subscriptions). KER-162 depends on this.

## Global Constraints

- Branch: `kplatis/ker-161-add-plans-and-subscriptions`, cut from `main`.
- Commit messages: `<type>(backend): ker-161 <description>`. Scope `backend` everywhere except the docs-only change, which still rides in a `backend` commit.
- Layers point inward only: `api/auth.py` and `scripts/` call services, services call crud, and crud holds no business logic. Crud uses SQL verbs (`insert_`, `select_`) and services use domain verbs (`register_`).
- Async all the way down. Every DB call is awaited on an `AsyncSession`.
- Plan values: exactly one, `Plan.FREE = "free"`. Postgres enum type name: `plan`.
- Limit value: `PLAN_LIMITS[Plan.FREE].monthly_summaries == 10`.
- `subscriptions.user_id` is unique, so each user has at most one row. It has an FK to `users.id` with `ondelete="cascade"`.
- Unit tests go in `backend/tests/unit/` with dependencies mocked. Integration tests go in `backend/tests/integration/` against `kerykes_test_db`. Never point tests at `kerykes_db`.
- Pre-commit runs ruff check and ruff format. Run `cd backend && uv run ruff check . && uv run ruff format .` before each commit.
- Integration tests need Postgres running and `kerykes_test_db` migrated. Run `just test-db-setup` once, and again after adding the migration in Task 1.

## File Structure

| File | Status | Responsibility |
|---|---|---|
| `backend/infrastructure/models/subscription.py` | Create | `Plan` enum and `Subscription` ORM model |
| `backend/infrastructure/alembic/versions/c4d8a1f2b3e5_add_subscriptions_table.py` | Create | Create the `plan` enum and the `subscriptions` table, and backfill existing users |
| `backend/infrastructure/alembic/env.py` | Modify | Import the subscription model so autogenerate sees it |
| `backend/api/crud/subscriptions.py` | Create | `SubscriptionItem`, `insert_subscription` (idempotent), `select_subscription_by_user_id` |
| `backend/api/services/subscriptions.py` | Create | `PlanLimits`, `PLAN_LIMITS`, `register_free_subscription` |
| `backend/api/auth.py` | Modify | `on_after_register` calls `register_free_subscription` |
| `backend/scripts/seed_user.py` | Modify | Give every seeded user a free subscription |
| `docs/architecture/c4.md` | Modify | Add `subscriptions` to the DB container label and the domain model |
| `backend/tests/integration/infrastructure/alembic/test_add_subscriptions_table.py` | Create | Model defaults and constraints, migration down/up and backfill |
| `backend/tests/integration/api/crud/test_subscriptions.py` | Create | Crud against the real DB |
| `backend/tests/unit/api/services/test_subscriptions.py` | Create | `PLAN_LIMITS` coverage, `register_free_subscription` with crud mocked |
| `backend/tests/integration/api/test_auth.py` | Create | `/auth/register` creates a free subscription |

---

### Task 0: Branch

- [ ] **Step 1: Create the branch**

```bash
cd /Users/konstantinosplatis/Projects/keryx
git checkout main && git pull
git checkout -b kplatis/ker-161-add-plans-and-subscriptions
```

---

### Task 1: `Subscription` model and migration

**Files:**
- Create: `backend/infrastructure/models/subscription.py`
- Create: `backend/infrastructure/alembic/versions/c4d8a1f2b3e5_add_subscriptions_table.py`
- Modify: `backend/infrastructure/alembic/env.py:8`
- Test: `backend/tests/integration/infrastructure/alembic/test_add_subscriptions_table.py`

**Interfaces:**
- Consumes: `infrastructure.base.Base`, `users.id` (a `GUID` column).
- Produces:
  - `infrastructure.models.subscription.Plan`, a StrEnum with `FREE = "free"`.
  - `infrastructure.models.subscription.Subscription`, an ORM model on table `subscriptions` with columns `id: str` (36 characters, Python-side uuid4 default), `user_id: uuid.UUID` (unique), `plan: Plan` (server default `free`), `created_at` and `updated_at` (timezone-aware, server default `now()`, and `updated_at` also changes on update).
  - Alembic revision `c4d8a1f2b3e5`, whose `down_revision` is `a7c2e5d91b03` (the current head).

- [ ] **Step 1: Write the failing tests**

Create `backend/tests/integration/infrastructure/alembic/test_add_subscriptions_table.py`:

```python
"""Integration tests for the `subscriptions` table and the `Subscription`
model (see
infrastructure/alembic/versions/c4d8a1f2b3e5_add_subscriptions_table.py and
infrastructure/models/subscription.py).

Runs against the real test Postgres database (see
tests/integration/conftest.py). `subscriptions` is not cleared by the shared
`db_session` fixture, so every test here deletes its own rows.
"""

import uuid
from datetime import datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DataError, IntegrityError

from infrastructure.models.subscription import Plan, Subscription
from infrastructure.models.user import User

_DOWN_REVISION = "a7c2e5d91b03"  # the revision immediately before this migration


def _new_user(user_id: uuid.UUID | None = None) -> User:
    return User(
        id=user_id or uuid.uuid4(),
        email=f"subscriber-{uuid.uuid4()}@example.com",
        hashed_password="x",
        is_active=True,
        is_superuser=False,
        is_verified=True,
    )


@pytest.fixture
async def user_id(db_session):
    user = _new_user()
    db_session.add(user)
    await db_session.commit()
    created_user_id = user.id
    yield created_user_id
    await db_session.rollback()
    await db_session.execute(
        delete(Subscription).where(Subscription.user_id == created_user_id)
    )
    await db_session.execute(delete(User).where(User.id == created_user_id))
    await db_session.commit()


async def test_subscription_defaults_to_free_with_generated_id(db_session, user_id):
    subscription = Subscription(user_id=user_id)
    db_session.add(subscription)
    await db_session.commit()
    await db_session.refresh(subscription)

    assert subscription.id is not None
    assert subscription.plan == Plan.FREE
    assert isinstance(subscription.created_at, datetime)
    assert subscription.created_at.tzinfo is not None
    assert isinstance(subscription.updated_at, datetime)


async def test_a_user_can_have_only_one_subscription(db_session, user_id):
    db_session.add(Subscription(user_id=user_id, plan=Plan.FREE))
    await db_session.commit()

    db_session.add(Subscription(user_id=user_id, plan=Plan.FREE))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_deleting_the_user_cascades_to_their_subscription(db_session, user_id):
    subscription = Subscription(user_id=user_id)
    db_session.add(subscription)
    await db_session.commit()
    subscription_id = subscription.id

    await db_session.execute(delete(User).where(User.id == user_id))
    await db_session.commit()

    remaining = await db_session.execute(
        select(Subscription).where(Subscription.id == subscription_id)
    )
    assert remaining.first() is None


async def test_plan_column_rejects_unknown_values(db_session, user_id):
    with pytest.raises(DataError):
        await db_session.execute(
            text(
                "INSERT INTO subscriptions (id, user_id, plan) "
                "VALUES (:id, :user_id, 'not-a-real-plan')"
            ),
            {"id": str(uuid.uuid4()), "user_id": user_id},
        )
        await db_session.commit()
    await db_session.rollback()


def _alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", "infrastructure/alembic")
    return config


async def _regclass(db_session, name: str):
    result = await db_session.execute(text("SELECT to_regclass(:name)"), {"name": name})
    return result.scalar()


async def test_migration_drops_table_and_backfills_free_plan_on_upgrade(db_session):
    """Downgrading past this migration removes `subscriptions`. A user
    created while it is gone gets a `free` row when upgrading back.

    NOTE: if this test fails between the downgrade and the final upgrade in
    the `finally` block, the test DB is left without the `subscriptions`
    table, which breaks every later test until `alembic upgrade head` is
    re-run.
    """
    config = _alembic_config()
    # Release any lock this session holds on `users` before the synchronous
    # alembic command (its own connection) drops a table with an FK to it.
    # See test_add_summaries_table.py for the full story.
    await db_session.rollback()
    command.downgrade(config, _DOWN_REVISION)
    user_id = uuid.uuid4()
    try:
        assert await _regclass(db_session, "subscriptions") is None

        db_session.add(_new_user(user_id))
        await db_session.commit()

        command.upgrade(config, "head")
        await db_session.rollback()

        plan = (
            await db_session.execute(
                text("SELECT plan FROM subscriptions WHERE user_id = :user_id"),
                {"user_id": user_id},
            )
        ).scalar_one()
        assert plan == "free"
    finally:
        await db_session.rollback()
        command.upgrade(config, "head")
        await db_session.execute(delete(User).where(User.id == user_id))
        await db_session.commit()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd backend && uv run pytest tests/integration/infrastructure/alembic/test_add_subscriptions_table.py -v`
Expected: collection error, `ModuleNotFoundError: No module named 'infrastructure.models.subscription'`.

- [ ] **Step 3: Write the model**

Create `backend/infrastructure/models/subscription.py`:

```python
import enum
from uuid import uuid4

from fastapi_users_db_sqlalchemy import GUID
from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import mapped_column

from infrastructure.base import Base


class Plan(enum.StrEnum):
    """The plan a user is subscribed to. What each plan allows lives in
    `api.services.subscriptions.PLAN_LIMITS`, not in the database, so a
    limit change is a deploy rather than a data migration. Adding a member
    here needs an `ALTER TYPE plan ADD VALUE` migration."""

    FREE = "free"


class Subscription(Base):
    """Which plan a user is on. Exactly one row per user: created on signup
    (api/auth.py), by the seed script (scripts/seed_user.py), and backfilled
    for pre-existing users by the migration that added this table."""

    __tablename__ = "subscriptions"

    id = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id = mapped_column(
        GUID, ForeignKey("users.id", ondelete="cascade"), nullable=False, unique=True
    )
    plan = mapped_column(
        Enum(
            Plan,
            name="plan",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=Plan.FREE,
        server_default=Plan.FREE.value,
    )
    created_at = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
```

- [ ] **Step 4: Register the model with Alembic**

In `backend/infrastructure/alembic/env.py`, change line 8 from

```python
from infrastructure.models import news, user  # noqa: F401
```

to

```python
from infrastructure.models import news, subscription, user  # noqa: F401
```

- [ ] **Step 5: Write the migration**

Create `backend/infrastructure/alembic/versions/c4d8a1f2b3e5_add_subscriptions_table.py`:

```python
"""add subscriptions table

Revision ID: c4d8a1f2b3e5
Revises: a7c2e5d91b03
Create Date: 2026-11-02 00:00:00.000000

"""

from collections.abc import Sequence

import fastapi_users_db_sqlalchemy
import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4d8a1f2b3e5"
down_revision: str | Sequence[str] | None = "a7c2e5d91b03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column(
            "user_id", fastapi_users_db_sqlalchemy.generics.GUID(), nullable=False
        ),
        sa.Column(
            "plan",
            sa.Enum("free", name="plan"),
            server_default="free",
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="cascade"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    # Every user that existed before this migration starts on the free plan.
    op.execute(
        "INSERT INTO subscriptions (id, user_id, plan) "
        "SELECT gen_random_uuid()::text, id, 'free' FROM users"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("subscriptions")
    sa.Enum(name="plan").drop(op.get_bind(), checkfirst=True)
```

- [ ] **Step 6: Migrate the test DB and run the tests**

Run: `just test-db-setup && cd backend && uv run pytest tests/integration/infrastructure/alembic/test_add_subscriptions_table.py -v`
Expected: 5 passed.

- [ ] **Step 7: Check that downgrade works cleanly against the test DB**

Run:
```bash
cd backend && POSTGRES_HOST=localhost POSTGRES_PORT=5433 POSTGRES_DB=kerykes_test_db \
  uv run alembic downgrade -1 && \
  POSTGRES_HOST=localhost POSTGRES_PORT=5433 POSTGRES_DB=kerykes_test_db \
  uv run alembic upgrade head
```
Expected: both commands exit 0.

- [ ] **Step 8: Lint and commit**

```bash
cd backend && uv run ruff check . && uv run ruff format .
cd .. && git add backend/infrastructure/models/subscription.py \
  backend/infrastructure/alembic/env.py \
  backend/infrastructure/alembic/versions/c4d8a1f2b3e5_add_subscriptions_table.py \
  backend/tests/integration/infrastructure/alembic/test_add_subscriptions_table.py
git commit -m "feat(backend): ker-161 add subscriptions table and plan enum

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Plan limits, crud and `register_free_subscription`

**Files:**
- Create: `backend/api/crud/subscriptions.py`
- Create: `backend/api/services/subscriptions.py`
- Test: `backend/tests/integration/api/crud/test_subscriptions.py`
- Test: `backend/tests/unit/api/services/test_subscriptions.py`

**Interfaces:**
- Consumes: `Plan` and `Subscription` from Task 1.
- Produces:
  - `api.crud.subscriptions.SubscriptionItem`, a pydantic model (`from_attributes`) with fields `id: str`, `user_id: uuid.UUID`, `plan: Plan`, `created_at: datetime`, `updated_at: datetime`.
  - `async def insert_subscription(user_id: uuid.UUID, plan: Plan, db: AsyncSession) -> None` is idempotent: it does nothing if the user already has a row, and it commits.
  - `async def select_subscription_by_user_id(user_id: uuid.UUID, db: AsyncSession) -> SubscriptionItem | None`.
  - `api.services.subscriptions.PlanLimits`, a frozen dataclass with `monthly_summaries: int`.
  - `api.services.subscriptions.PLAN_LIMITS: dict[Plan, PlanLimits]`. KER-162 reads `PLAN_LIMITS[subscription.plan].monthly_summaries`.
  - `async def register_free_subscription(user_id: uuid.UUID, db: AsyncSession) -> None`, which is idempotent.

- [ ] **Step 1: Write the failing crud integration tests**

Create `backend/tests/integration/api/crud/test_subscriptions.py`:

```python
"""Integration tests for api/crud/subscriptions.py against the real test
DB. The `test_user` fixture (tests/integration/api/conftest.py) deletes
every user on teardown, which cascades to `subscriptions`."""

import uuid

from sqlalchemy import func, select

from api.crud.subscriptions import insert_subscription, select_subscription_by_user_id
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
```

- [ ] **Step 2: Write the failing service unit tests**

Create `backend/tests/unit/api/services/test_subscriptions.py`:

```python
"""Unit tests for api/services/subscriptions.py, with the crud layer
mocked out."""

from unittest.mock import AsyncMock, patch

from api.services.subscriptions import PLAN_LIMITS, register_free_subscription
from infrastructure.models.subscription import Plan


def test_every_plan_has_limits():
    assert set(PLAN_LIMITS) == set(Plan)


def test_free_plan_allows_ten_summaries_a_month():
    assert PLAN_LIMITS[Plan.FREE].monthly_summaries == 10


async def test_register_free_subscription_inserts_a_free_plan():
    with patch(
        "api.services.subscriptions.insert_subscription", AsyncMock()
    ) as mock_insert:
        await register_free_subscription("user-id", "db")

    mock_insert.assert_awaited_once_with("user-id", Plan.FREE, "db")
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `cd backend && uv run pytest tests/unit/api/services/test_subscriptions.py tests/integration/api/crud/test_subscriptions.py -v`
Expected: collection errors, `ModuleNotFoundError: No module named 'api.services.subscriptions'` and `No module named 'api.crud.subscriptions'`.

- [ ] **Step 4: Write the crud module**

Create `backend/api/crud/subscriptions.py`:

```python
import uuid
from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.models.subscription import Plan, Subscription


class SubscriptionItem(BaseModel):
    class Config:
        from_attributes = True

    id: str
    user_id: uuid.UUID
    plan: Plan
    created_at: datetime
    updated_at: datetime


async def insert_subscription(user_id: uuid.UUID, plan: Plan, db: AsyncSession) -> None:
    """Inserts the user's subscription, or does nothing if they already
    have one (`user_id` is unique), so callers can run it more than once."""
    stmt = (
        pg_insert(Subscription)
        .values(user_id=user_id, plan=plan)
        .on_conflict_do_nothing(index_elements=[Subscription.user_id])
    )
    await db.execute(stmt)
    await db.commit()


async def select_subscription_by_user_id(
    user_id: uuid.UUID, db: AsyncSession
) -> SubscriptionItem | None:
    result = await db.execute(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    subscription = result.scalar_one_or_none()
    if subscription is None:
        return None
    return SubscriptionItem.model_validate(subscription)
```

- [ ] **Step 5: Write the service module**

Create `backend/api/services/subscriptions.py`:

```python
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.subscriptions import insert_subscription
from infrastructure.models.subscription import Plan


@dataclass(frozen=True)
class PlanLimits:
    """What a plan allows. Add a field here when a new limit is introduced."""

    monthly_summaries: int


PLAN_LIMITS: dict[Plan, PlanLimits] = {
    Plan.FREE: PlanLimits(monthly_summaries=10),
}


async def register_free_subscription(user_id: uuid.UUID, db: AsyncSession) -> None:
    """Puts a new user on the free plan. Safe to call for a user who
    already has a subscription: their existing row is left untouched."""
    await insert_subscription(user_id, Plan.FREE, db)
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `cd backend && uv run pytest tests/unit/api/services/test_subscriptions.py tests/integration/api/crud/test_subscriptions.py -v`
Expected: 6 passed.

- [ ] **Step 7: Lint and commit**

```bash
cd backend && uv run ruff check . && uv run ruff format .
cd .. && git add backend/api/crud/subscriptions.py backend/api/services/subscriptions.py \
  backend/tests/integration/api/crud/test_subscriptions.py \
  backend/tests/unit/api/services/test_subscriptions.py
git commit -m "feat(backend): ker-161 add plan limits and subscription crud

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Subscribe new and seeded users, and update the docs

**Files:**
- Modify: `backend/api/auth.py:34-39` (`on_after_register`)
- Modify: `backend/scripts/seed_user.py` (`seed_user`)
- Modify: `docs/architecture/c4.md:74` and `docs/architecture/c4.md:195`
- Test: `backend/tests/integration/api/test_auth.py`

**Interfaces:**
- Consumes: `register_free_subscription(user_id, db)` from Task 2, `select_subscription_by_user_id(user_id, db)` from Task 2 (tests only), and `Plan` from Task 1.
- Produces: the guarantee that every user created through `/auth/register` or `just seed` has a `free` subscription row. KER-162 relies on this.

- [ ] **Step 1: Write the failing integration test**

Create `backend/tests/integration/api/test_auth.py`:

```python
"""Integration tests for `UserManager` hooks in api/auth.py that aren't
about email verification (see routers/test_auth_verify.py for those).

`send_email` is patched so registering never calls Resend."""

import uuid
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.subscriptions import select_subscription_by_user_id
from api.main import app
from infrastructure.models.subscription import Plan
from infrastructure.models.user import Bookmark, User, Vote, selected_tags


@pytest.fixture(autouse=True)
async def _cleanup_users(db_session: AsyncSession):
    """Registered users aren't covered by any shared fixture's teardown.
    Deleting them cascades to `subscriptions`."""
    yield
    await db_session.execute(delete(Vote))
    await db_session.execute(delete(Bookmark))
    await db_session.execute(delete(selected_tags))
    await db_session.execute(delete(User))
    await db_session.commit()


async def test_register_puts_the_new_user_on_the_free_plan(monkeypatch, db_session):
    monkeypatch.setattr("api.auth.send_email", AsyncMock())

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/auth/register",
            json={"email": "new-user@example.com", "password": "s3cr3t-password"},
        )

    assert response.status_code == 201
    subscription = await select_subscription_by_user_id(
        uuid.UUID(response.json()["id"]), db_session
    )
    assert subscription is not None
    assert subscription.plan == Plan.FREE
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `cd backend && uv run pytest tests/integration/api/test_auth.py -v`
Expected: FAIL at `assert subscription is not None`.

- [ ] **Step 3: Create the subscription on register**

In `backend/api/auth.py`, add the import next to the other `api.services` imports:

```python
from api.services.subscriptions import register_free_subscription
```

and change `on_after_register` to:

```python
    async def on_after_register(self, user: User, request: Request | None = None):
        logger.info(f"User {user.id} has registered.")
        # Not best-effort like the verification email below: a user
        # without a subscription can't be checked against plan limits
        # (KER-162), so a failure here should surface as an error.
        await register_free_subscription(user.id, self.user_db.session)
        try:
            await self.request_verify(user, request)
        except Exception:
            logger.exception("Failed to start email verification for user %s", user.id)
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `cd backend && uv run pytest tests/integration/api/test_auth.py tests/integration/api/routers/test_auth_verify.py -v`
Expected: all pass, including the existing verification tests.

- [ ] **Step 5: Subscribe seeded users**

`scripts/seed_user.py` creates users through `user_manager.user_db.create`, which skips `on_after_register`, and `just e2e` reseeds a freshly dropped database on every run. Without this step, every seeded account would have no subscription.

In `backend/scripts/seed_user.py`, add the import:

```python
from api.services.subscriptions import register_free_subscription
```

and replace the user-creation block at the top of `seed_user()`:

```python
        await _get_or_create_user(
            user_manager, SUPERUSER_EMAIL, SUPERUSER_PASSWORD, is_superuser=True
        )
        test_user = await _get_or_create_user(
            user_manager, TEST_USER_EMAIL, TEST_USER_PASSWORD, is_superuser=False
        )
        for email in E2E_FIXTURE_EMAILS:
            await _get_or_create_user(
                user_manager, email, E2E_FIXTURE_PASSWORD, is_superuser=False
            )
```

with:

```python
        superuser = await _get_or_create_user(
            user_manager, SUPERUSER_EMAIL, SUPERUSER_PASSWORD, is_superuser=True
        )
        test_user = await _get_or_create_user(
            user_manager, TEST_USER_EMAIL, TEST_USER_PASSWORD, is_superuser=False
        )
        fixture_users = [
            await _get_or_create_user(
                user_manager, email, E2E_FIXTURE_PASSWORD, is_superuser=False
            )
            for email in E2E_FIXTURE_EMAILS
        ]

        # _get_or_create_user bypasses on_after_register (see its
        # docstring), which is where real signups get their subscription.
        # Idempotent, so re-seeding leaves existing rows alone.
        for user in [superuser, test_user, *fixture_users]:
            await register_free_subscription(user.id, db)
```

- [ ] **Step 6: Verify the seed against the dev DB**

Run:
```bash
just migrate && just seed
docker exec postgres psql -U kerykes_user -d kerykes_db -tc \
  "SELECT count(*) FROM users u LEFT JOIN subscriptions s ON s.user_id = u.id WHERE s.id IS NULL"
```
Expected: the seed finishes without errors and the query prints `0`. Run `just seed` a second time and confirm it still succeeds, which shows the step is idempotent.

- [ ] **Step 7: Update the C4 doc**

In `docs/architecture/c4.md`, line 74, add `subscriptions` to the database label:

```
        db[("<b>Database</b><br/>[Container: PostgreSQL 16]<br/>News, tags, regions, groups,<br/>users, subscriptions, votes,<br/>bookmarks, feed cache, summaries")]
```

In the domain model ER diagram, after the `USERS ||--o{ SUMMARIES : requests` line (line 195), add:

```
    USERS ||--|| SUBSCRIPTIONS : "is on a plan"
```

- [ ] **Step 8: Run the whole backend suite**

Run: `cd backend && uv run pytest tests/unit && uv run pytest tests/integration`
Expected: all pass.

- [ ] **Step 9: Lint and commit**

```bash
cd backend && uv run ruff check . && uv run ruff format .
cd .. && git add backend/api/auth.py backend/scripts/seed_user.py \
  backend/tests/integration/api/test_auth.py docs/architecture/c4.md
git commit -m "feat(backend): ker-161 give new and seeded users a free subscription

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Out of scope (KER-162)

- Counting summary usage, the quota check, the 429 response and the `quota` field in the summaries API.
- Any frontend change.
