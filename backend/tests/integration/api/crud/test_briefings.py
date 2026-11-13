"""Integration tests for api/crud/briefings.py. `user_briefings` cascades on
user delete, so `test_user`'s teardown clears both briefing tables."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text, update
from sqlalchemy.exc import IntegrityError

from api.crud.briefings import (
    BriefingItemRow,
    lock_briefing,
    lock_or_create_draft,
    replace_briefing_items,
    select_draft_briefing,
    select_latest_opened_briefing,
    select_opened_briefing_before,
    select_readers_showing_candidates,
    select_shown_briefing_items,
    select_visible_items_in_tiers,
    update_briefing_opened_at,
)
from api.database import SessionLocal
from infrastructure.models.briefing import BriefingTier, UserBriefing

NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)


def item(
    candidate_id: str, tier: BriefingTier, position: int | None
) -> BriefingItemRow:
    return BriefingItemRow(
        candidate_id=candidate_id,
        merged_item_ids=[candidate_id, f"{candidate_id}-other"],
        tier=tier,
        position=position,
        affinity=1.5,
        importance=0.8,
        publisher_count=3,
        matched={"tags": ["AI"], "regions": [], "entities": ["NATO"]},
        why="Matched: AI (Priority)." if tier != BriefingTier.NONE else None,
        is_new=True,
    )


async def open_briefing(db_session, briefing_id: str, opened_at: datetime) -> None:
    await db_session.execute(
        update(UserBriefing)
        .where(UserBriefing.id == briefing_id)
        .values(opened_at=opened_at)
    )
    await db_session.commit()


async def test_lock_or_create_draft_creates_one_draft_and_reuses_it(
    db_session, test_user
):
    first = await lock_or_create_draft(test_user.id, NOW, db_session)
    await db_session.commit()
    second = await lock_or_create_draft(test_user.id, NOW, db_session)
    await db_session.commit()

    assert first.id == second.id
    assert first.opened_at is None
    assert first.user_id == test_user.id


async def test_opening_a_draft_lets_a_new_draft_be_created(db_session, test_user):
    first = await lock_or_create_draft(test_user.id, NOW, db_session)
    await db_session.commit()
    await open_briefing(db_session, first.id, NOW)

    second = await lock_or_create_draft(test_user.id, NOW, db_session)
    await db_session.commit()

    assert second.id != first.id
    assert second.opened_at is None


async def test_the_database_refuses_a_second_draft_per_user(db_session, test_user):
    db_session.add_all(
        [
            UserBriefing(
                user_id=test_user.id,
                window_start=NOW,
                window_end=NOW,
                computed_at=NOW,
            ),
            UserBriefing(
                user_id=test_user.id,
                window_start=NOW,
                window_end=NOW,
                computed_at=NOW,
            ),
        ]
    )
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()


async def test_replace_briefing_items_replaces_items_and_window(db_session, test_user):
    draft = await lock_or_create_draft(test_user.id, NOW, db_session)
    start = NOW - timedelta(hours=24)
    await replace_briefing_items(
        draft.id,
        start,
        NOW,
        NOW,
        [item("a", BriefingTier.LEAD, 1), item("b", BriefingTier.NONE, None)],
        db_session,
    )
    later = NOW + timedelta(minutes=30)
    await lock_or_create_draft(test_user.id, later, db_session)
    await replace_briefing_items(
        draft.id, start, later, later, [item("c", BriefingTier.TOPICS, 1)], db_session
    )

    shown = await select_shown_briefing_items(draft.id, db_session)
    locked = await lock_briefing(draft.id, db_session)
    await db_session.commit()

    assert [i.candidate_id for i in shown] == ["c"]
    assert locked is not None
    assert locked.window_start == start
    assert locked.window_end == later
    assert locked.computed_at == later


async def test_select_shown_items_skips_none_and_keeps_position_order(
    db_session, test_user
):
    draft = await lock_or_create_draft(test_user.id, NOW, db_session)
    await replace_briefing_items(
        draft.id,
        NOW,
        NOW,
        NOW,
        [
            item("second", BriefingTier.TOPICS, 2),
            item("first", BriefingTier.LEAD, 1),
            item("leftover", BriefingTier.NONE, None),
        ],
        db_session,
    )

    shown = await select_shown_briefing_items(draft.id, db_session)

    assert [i.candidate_id for i in shown] == ["first", "second"]
    assert shown[0].matched == {"tags": ["AI"], "regions": [], "entities": ["NATO"]}
    assert shown[0].merged_item_ids == ["first", "first-other"]
    assert shown[0].tier == BriefingTier.LEAD


async def test_latest_opened_and_the_one_before_it(db_session, test_user):
    older = await lock_or_create_draft(test_user.id, NOW, db_session)
    await db_session.commit()
    await open_briefing(db_session, older.id, NOW - timedelta(hours=10))
    newer = await lock_or_create_draft(test_user.id, NOW, db_session)
    await db_session.commit()
    await open_briefing(db_session, newer.id, NOW - timedelta(hours=1))
    await lock_or_create_draft(test_user.id, NOW, db_session)  # an unopened draft
    await db_session.commit()

    latest = await select_latest_opened_briefing(test_user.id, db_session)
    before = await select_opened_briefing_before(
        test_user.id, latest.opened_at, db_session
    )
    first_ever = await select_opened_briefing_before(
        test_user.id, before.opened_at, db_session
    )

    assert latest.id == newer.id
    assert before.id == older.id
    assert first_ever is None


async def test_latest_opened_is_none_for_a_user_who_never_opened_one(
    db_session, test_user
):
    await lock_or_create_draft(test_user.id, NOW, db_session)
    await db_session.commit()

    assert await select_latest_opened_briefing(test_user.id, db_session) is None


async def test_select_draft_briefing_returns_the_draft_only(db_session, test_user):
    assert await select_draft_briefing(test_user.id, db_session) is None
    draft = await lock_or_create_draft(test_user.id, NOW, db_session)
    await db_session.commit()

    assert (await select_draft_briefing(test_user.id, db_session)).id == draft.id

    await update_briefing_opened_at(draft.id, NOW, db_session)
    assert await select_draft_briefing(test_user.id, db_session) is None


async def test_update_briefing_opened_at_sets_and_returns_it(db_session, test_user):
    draft = await lock_or_create_draft(test_user.id, NOW, db_session)
    await db_session.commit()

    opened = await update_briefing_opened_at(draft.id, NOW, db_session)

    assert opened.id == draft.id
    assert opened.opened_at == NOW


async def _wait_until_a_session_waits_on_a_lock(timeout: float = 5.0) -> None:
    # A fresh session per poll: pg_stat_activity is snapshotted per transaction.
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        async with SessionLocal() as probe:
            waiting = (
                await probe.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity "
                        "WHERE wait_event_type = 'Lock' "
                        "AND datname = current_database()"
                    )
                )
            ).scalar_one()
        if waiting:
            return
        await asyncio.sleep(0.05)
    raise AssertionError("no session ever waited on the draft lock")


async def test_lock_or_create_draft_makes_a_new_draft_if_opened_meanwhile(
    db_session, test_user
):
    first = await lock_or_create_draft(test_user.id, NOW, db_session)
    await db_session.commit()
    # db_session now holds the row lock on the draft until it commits.
    await lock_or_create_draft(test_user.id, NOW, db_session)

    async def lock_in_another_session():
        async with SessionLocal() as other:
            draft = await lock_or_create_draft(test_user.id, NOW, other)
            await other.commit()
            return draft

    waiter = asyncio.create_task(lock_in_another_session())
    await _wait_until_a_session_waits_on_a_lock()
    # Opening commits, which releases the lock the other session waits on.
    await update_briefing_opened_at(first.id, NOW, db_session)

    second = await asyncio.wait_for(waiter, timeout=5)
    assert second.id != first.id
    assert second.opened_at is None


async def _briefing_with(db_session, user_id, items, opened_at=None) -> str:
    draft = await lock_or_create_draft(user_id, NOW, db_session)
    await replace_briefing_items(draft.id, NOW, NOW, NOW, items, db_session)
    if opened_at is not None:
        await open_briefing(db_session, draft.id, opened_at)
    return draft.id


def tiered(candidate_id: str, tier: BriefingTier, publisher_count: int = 3):
    row = item(candidate_id, tier, None if tier == BriefingTier.NONE else 1)
    return row.model_copy(update={"publisher_count": publisher_count})


async def test_visible_items_cover_the_draft_and_the_latest_opened_only(
    db_session, test_user
):
    await _briefing_with(
        db_session,
        test_user.id,
        [tiered("old", BriefingTier.LEAD)],
        opened_at=NOW - timedelta(days=2),
    )
    await _briefing_with(
        db_session,
        test_user.id,
        [tiered("shared", BriefingTier.LEAD, 2), tiered("current", BriefingTier.WORLD)],
        opened_at=NOW - timedelta(days=1),
    )
    await _briefing_with(
        db_session,
        test_user.id,
        [
            tiered("shared", BriefingTier.TOPICS, 5),
            tiered("also", BriefingTier.ALSO),
            tiered("unpicked", BriefingTier.NONE),
        ],
    )

    rows = await select_visible_items_in_tiers(
        [test_user.id],
        [BriefingTier.LEAD, BriefingTier.TOPICS, BriefingTier.WORLD],
        db_session,
    )

    assert [(r.candidate_id, r.publisher_count) for r in rows] == [
        ("current", 3),
        ("shared", 5),
    ]


async def test_visible_items_only_cover_the_given_users(db_session, test_user):
    await _briefing_with(db_session, test_user.id, [tiered("a", BriefingTier.LEAD)])

    assert (
        await select_visible_items_in_tiers([], [BriefingTier.LEAD], db_session) == []
    )
    assert (
        await select_visible_items_in_tiers(
            [uuid.uuid4()], [BriefingTier.LEAD], db_session
        )
        == []
    )


async def test_readers_showing_candidates(db_session, test_user, superuser):
    await _briefing_with(
        db_session,
        test_user.id,
        [tiered("old", BriefingTier.LEAD)],
        opened_at=NOW - timedelta(days=2),
    )
    await _briefing_with(
        db_session,
        test_user.id,
        [tiered("current", BriefingTier.ALSO)],
        opened_at=NOW - timedelta(days=1),
    )
    await _briefing_with(
        db_session,
        test_user.id,
        [tiered("draft", BriefingTier.LEAD), tiered("unpicked", BriefingTier.NONE)],
    )

    # A second reader whose draft shares "draft" and has its own "theirs".
    await _briefing_with(
        db_session,
        superuser.id,
        [tiered("draft", BriefingTier.TOPICS), tiered("theirs", BriefingTier.LEAD)],
    )

    readers = await select_readers_showing_candidates(
        ["old", "current", "draft", "unpicked", "theirs", "elsewhere"], db_session
    )

    # "old" is in an earlier opened briefing, "unpicked" has tier none.
    assert readers == {
        test_user.id: ["current", "draft"],
        superuser.id: ["draft", "theirs"],
    }


async def test_readers_showing_no_candidates(db_session):
    assert await select_readers_showing_candidates([], db_session) == {}
