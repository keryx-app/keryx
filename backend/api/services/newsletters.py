"""Business logic for the email newsletter: when each reader's next
newsletter is due, storing their newsletter preference, the hourly run
that turns due preferences into deliveries, and the signed one-click
unsubscribe token (see
docs/superpowers/specs/2026-11-08-newsletter-design.md). It also writes and
sends each delivery (`prepare_newsletter` -> `generate_newsletter` ->
`send_newsletter`, one Inngest step each).

All timezone and DST handling lives in `compute_next_send_at`, so the rest
of the system only ever compares UTC instants.
"""

import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import jwt
from fastapi_users.jwt import decode_jwt, generate_jwt
from sqlalchemy.ext.asyncio import AsyncSession

from api.crud.newsletters import (
    NewsletterPreferenceItem,
    delete_newsletter_preference,
    insert_newsletter_delivery,
    select_due_newsletter_preferences,
    select_newsletter_delivery,
    select_newsletter_preference,
    update_newsletter_delivery_outcome,
    update_newsletter_delivery_summary,
    update_newsletter_next_send_at,
    upsert_newsletter_preference,
)
from api.crud.summaries import (
    insert_summary,
    select_summary_status,
    select_summary_topics_with_sources,
    select_summary_window,
)
from api.crud.users import select_user_by_id
from api.services.email import send_email
from api.services.email_templates import (
    NewsletterArticle,
    NewsletterTopic,
    render_newsletter_email,
)
from api.services.summaries import (
    generate_summary_content,
    select_ranked_topic_candidates,
)
from api.settings import get_auth_settings, get_email_settings
from infrastructure.models.newsletter import (
    NewsletterDeliveryStatus,
    NewsletterFrequency,
    Weekday,
)
from infrastructure.models.summary import SummaryKind, SummaryStatus

_DAYS_TO_SEARCH = 8
"""Today plus a full week: enough to reach any weekly slot, including
today's weekday when today's hour has already passed."""

_PYTHON_WEEKDAY: dict[Weekday, int] = {
    Weekday.MONDAY: 0,
    Weekday.TUESDAY: 1,
    Weekday.WEDNESDAY: 2,
    Weekday.THURSDAY: 3,
    Weekday.FRIDAY: 4,
    Weekday.SATURDAY: 5,
    Weekday.SUNDAY: 6,
}
"""`Weekday` to Python's `date.weekday()` numbering. The only place
weekday numbers exist; everything else uses `Weekday` names."""


def _local_slot_in_utc(day: date, send_hour: int, zone: ZoneInfo) -> datetime:
    """`send_hour:00` on `day` in `zone`, as UTC. Uses `fold=0` (the
    default), which resolves both DST edge cases the way the spec asks: an
    hour skipped by spring-forward maps to the instant the clocks jump (the
    next valid instant), and an hour repeated by fall-back maps to its first
    occurrence."""
    return datetime.combine(day, time(send_hour), tzinfo=zone).astimezone(UTC)


def compute_next_send_at(
    frequency: NewsletterFrequency,
    send_hour: int,
    weekday: Weekday | None,
    timezone: str,
    after: datetime,
) -> datetime:
    """The first local `send_hour:00` in `timezone` -- on `weekday` for
    weekly -- strictly after `after`, in UTC. `after` must be
    timezone-aware."""
    if frequency == NewsletterFrequency.WEEKLY and weekday is None:
        raise ValueError("A weekly newsletter needs a weekday")

    zone = ZoneInfo(timezone)
    local_today = after.astimezone(zone).date()
    for offset in range(_DAYS_TO_SEARCH):
        day = local_today + timedelta(days=offset)
        if (
            frequency == NewsletterFrequency.WEEKLY
            and day.weekday() != _PYTHON_WEEKDAY[weekday]
        ):
            continue
        candidate = _local_slot_in_utc(day, send_hour, zone)
        if candidate > after:
            return candidate
    raise AssertionError("unreachable: every schedule has a slot within 8 days")


async def get_newsletter_preference(
    user_id: uuid.UUID, db: AsyncSession
) -> NewsletterPreferenceItem | None:
    """The user's newsletter preference, or `None` when it is off."""
    return await select_newsletter_preference(user_id, db)


async def update_newsletter_preference(
    user_id: uuid.UUID,
    frequency: NewsletterFrequency,
    send_hour: int,
    weekday: Weekday | None,
    timezone: str,
    db: AsyncSession,
    now: datetime | None = None,
) -> NewsletterPreferenceItem:
    """Turns the newsletter on or changes its schedule, recomputing when it
    is next due. Callers validate `timezone`, `send_hour` and `weekday`
    (api/routers/users_me/schemas.py). Deliberately leaves
    `User.preferences_updated_at` alone: the newsletter doesn't change the
    feed, so it must not mark on-demand summaries stale."""
    next_send_at = compute_next_send_at(
        frequency, send_hour, weekday, timezone, after=now or datetime.now(UTC)
    )
    return await upsert_newsletter_preference(
        user_id, frequency, send_hour, weekday, timezone, next_send_at, db
    )


async def disable_newsletter(user_id: uuid.UUID, db: AsyncSession) -> None:
    """Turns the newsletter off. A no-op if it is already off."""
    await delete_newsletter_preference(user_id, db)


UNSUBSCRIBE_TOKEN_AUDIENCE = "newsletter-unsubscribe"
"""The token's purpose, carried as its JWT audience. Tokens signed for any
other purpose with the same secret (fastapi-users' verify and reset tokens)
fail verification."""


class InvalidUnsubscribeTokenError(Exception):
    """The unsubscribe token is malformed, tampered with, or not an
    unsubscribe token."""


def sign_unsubscribe_token(user_id: uuid.UUID) -> str:
    """A token that unsubscribes `user_id` from the newsletter, for the
    one-click link in every newsletter email. Signed the same way as
    fastapi-users' verify tokens, but never expires: the link must keep
    working in old emails."""
    return generate_jwt(
        {"sub": str(user_id), "aud": UNSUBSCRIBE_TOKEN_AUDIENCE},
        get_auth_settings().token_secret,
    )


def verify_unsubscribe_token(token: str) -> uuid.UUID:
    """The user id `token` was signed for. Raises
    `InvalidUnsubscribeTokenError` if it isn't a valid unsubscribe token."""
    try:
        claims = decode_jwt(
            token,
            get_auth_settings().token_secret,
            [UNSUBSCRIBE_TOKEN_AUDIENCE],
        )
        return uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError) as exc:
        raise InvalidUnsubscribeTokenError("Invalid unsubscribe token") from exc


async def unsubscribe_newsletter(token: str, db: AsyncSession) -> None:
    """Turns off the newsletter for the user `token` was signed for, without
    a login. Idempotent: an already unsubscribed (or deleted) user is a
    no-op. Raises `InvalidUnsubscribeTokenError` for a bad token."""
    user_id = verify_unsubscribe_token(token)
    await disable_newsletter(user_id, db)


async def schedule_due_newsletters(now: datetime, db: AsyncSession) -> list[str]:
    """Records one pending delivery for every reader whose newsletter is due
    at `now` and moves each of them to their following slot. Returns the ids
    of the deliveries this run inserted.

    Runs as one transaction: the due rows stay locked until the commit, and
    rows another run already holds are skipped, so overlapping runs never
    double-schedule. A slot that already has a delivery inserts nothing but
    still advances. The next slot is computed from `now`, not from the slot
    that came due, so a reader missed by several runs gets one late
    newsletter instead of one per missed slot."""
    delivery_ids: list[str] = []
    for preference in await select_due_newsletter_preferences(now, db):
        delivery_id = await insert_newsletter_delivery(
            preference.user_id, preference.next_send_at, db
        )
        if delivery_id is not None:
            delivery_ids.append(delivery_id)
        next_send_at = compute_next_send_at(
            preference.frequency,
            preference.send_hour,
            preference.weekday,
            preference.timezone,
            after=now,
        )
        await update_newsletter_next_send_at(preference.user_id, next_send_at, db)
    await db.commit()
    return delivery_ids


_NEWSLETTER_WINDOWS: dict[NewsletterFrequency, timedelta] = {
    NewsletterFrequency.DAILY: timedelta(hours=24),
    NewsletterFrequency.WEEKLY: timedelta(days=7),
}

_FAILED_SUMMARY_MISSING = "Summary is missing"
_SKIPPED_INACTIVE = "Account is inactive"
_SKIPPED_UNVERIFIED = "Email address is not verified"
_SKIPPED_TURNED_OFF = "Newsletter was turned off"
_SKIPPED_NO_NEWS = "No news in the window"
_SKIPPED_NO_TOPICS = "Summary has no topics"
_FAILED_GENERATION = "Summary generation failed"


def compute_newsletter_window(
    frequency: NewsletterFrequency, scheduled_for: datetime
) -> tuple[datetime, datetime]:
    """The news a newsletter covers: the 24 h (daily) or 7 days (weekly)
    before the slot it was scheduled for. Ending at the slot rather than
    at the actual send keeps consecutive newsletters back to back, however
    late a send runs."""
    return scheduled_for - _NEWSLETTER_WINDOWS[frequency], scheduled_for


async def _skip(delivery_id: str, reason: str, db: AsyncSession) -> None:
    await update_newsletter_delivery_outcome(
        delivery_id, NewsletterDeliveryStatus.SKIPPED, db, error=reason
    )


async def prepare_newsletter(delivery_id: str, db: AsyncSession) -> dict | None:
    """First step of a delivery: decides whether there is anything to send
    and, if so, creates the newsletter summary. Returns the summary id and
    the topics to write, or `None` when the delivery is finished (skipped
    here, or already finished by an earlier run).

    Safe to retry: a summary linked by an earlier attempt is reused.
    Never reads or writes `User.last_seen_at` -- that belongs to on-demand
    summaries."""
    delivery = await select_newsletter_delivery(delivery_id, db)
    if delivery is None or delivery.status != NewsletterDeliveryStatus.PENDING:
        return None

    user = await select_user_by_id(delivery.user_id, db)
    if user is None or not user.is_active:
        await _skip(delivery_id, _SKIPPED_INACTIVE, db)
        return None
    if not user.is_verified:
        await _skip(delivery_id, _SKIPPED_UNVERIFIED, db)
        return None
    preference = await select_newsletter_preference(delivery.user_id, db)
    if preference is None:
        await _skip(delivery_id, _SKIPPED_TURNED_OFF, db)
        return None

    window_start, window_end = compute_newsletter_window(
        preference.frequency, delivery.scheduled_for
    )
    candidates = await select_ranked_topic_candidates(
        delivery.user_id, window_start, window_end, db
    )
    if not candidates:
        await _skip(delivery_id, _SKIPPED_NO_NEWS, db)
        return None

    summary_id = delivery.summary_id
    if summary_id is None:
        summary = await insert_summary(
            delivery.user_id,
            window_start,
            window_end,
            db,
            kind=SummaryKind.NEWSLETTER,
        )
        await update_newsletter_delivery_summary(delivery_id, summary.id, db)
        summary_id = summary.id
    return {
        "summary_id": summary_id,
        "topics": [
            {"tag_id": candidate.tag_id, "entry_ids": candidate.entry_ids}
            for candidate in candidates
        ],
    }


async def generate_newsletter(
    delivery_id: str, summary_id: str, topics: list[dict], db: AsyncSession
) -> bool:
    """Second step: writes the summary with the same generator as on-demand
    summaries. Returns whether the email should be sent. A failed summary
    fails the delivery for good -- no catch-up send, the next newsletter
    goes out as scheduled. Safe to retry: a summary that is no longer
    pending is not generated again."""
    status = await select_summary_status(summary_id, db)
    if status == SummaryStatus.PENDING:
        await generate_summary_content(summary_id, topics, db)
        status = await select_summary_status(summary_id, db)

    if status != SummaryStatus.COMPLETED:
        await update_newsletter_delivery_outcome(
            delivery_id, NewsletterDeliveryStatus.FAILED, db, error=_FAILED_GENERATION
        )
        return False
    if not await select_summary_topics_with_sources(summary_id, db):
        await _skip(delivery_id, _SKIPPED_NO_TOPICS, db)
        return False
    return True


async def send_newsletter(delivery_id: str, db: AsyncSession) -> None:
    """Last step: renders and emails the newsletter, then marks it sent.
    A Resend error propagates so Inngest retries this step alone; the
    delivery id doubles as Resend's idempotency key, so a retry after a
    send that did go through never emails twice."""
    delivery = await select_newsletter_delivery(delivery_id, db)
    if (
        delivery is None
        or delivery.status != NewsletterDeliveryStatus.PENDING
        or delivery.summary_id is None
    ):
        return
    preference = await select_newsletter_preference(delivery.user_id, db)
    if preference is None:
        await _skip(delivery_id, _SKIPPED_TURNED_OFF, db)
        return
    user = await select_user_by_id(delivery.user_id, db)
    if user is None:
        return

    topics = await select_summary_topics_with_sources(delivery.summary_id, db)
    # The window the summary was written for, not one recomputed from the
    # current preference: keeps the subject and payload stable across retries.
    window = await select_summary_window(delivery.summary_id, db)
    if window is None:
        await update_newsletter_delivery_outcome(
            delivery_id,
            NewsletterDeliveryStatus.FAILED,
            db,
            error=_FAILED_SUMMARY_MISSING,
        )
        return
    window_start, window_end = window
    frontend_url = get_email_settings().frontend_url
    token = sign_unsubscribe_token(user.id)
    email = render_newsletter_email(
        to=user.email,
        frequency=preference.frequency,
        window_start=window_start,
        window_end=window_end,
        timezone=preference.timezone,
        topics=[
            NewsletterTopic(
                title=topic.tag_title,
                text=topic.text,
                articles=tuple(
                    NewsletterArticle(
                        title=source.title, url=source.url, source=source.source_name
                    )
                    for source in topic.sources
                ),
            )
            for topic in topics
        ],
        unsubscribe_url=f"{frontend_url}/newsletter/unsubscribe?token={token}",
        manage_url=f"{frontend_url}/settings/preferences?tab=newsletter",
        app_url=frontend_url,
    )
    resend_id = await send_email(
        to=user.email,
        subject=email.subject,
        html=email.html,
        text=email.text,
        inline_images=email.inline_images,
        headers={
            # One-click unsubscribe (RFC 8058) posts straight to the API.
            "List-Unsubscribe": (
                f"<{frontend_url}/api/newsletter/unsubscribe?token={token}>"
            ),
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
        idempotency_key=delivery.id,
    )
    await update_newsletter_delivery_outcome(
        delivery_id, NewsletterDeliveryStatus.SENT, db, resend_id=resend_id
    )


async def fail_newsletter_delivery(
    delivery_id: str, error: str, db: AsyncSession
) -> None:
    """Marks a delivery failed once its retries ran out. A no-op if it
    already finished."""
    await update_newsletter_delivery_outcome(
        delivery_id, NewsletterDeliveryStatus.FAILED, db, error=error
    )
