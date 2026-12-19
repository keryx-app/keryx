"""Unit tests for api/domains/newsletters/service/delivery.py. `compute_next_send_at` is
pure; the service functions run with the crud layer mocked out."""

import uuid
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import jwt
import pytest
from fastapi_users.jwt import generate_jwt

from api.domains.newsletters.service.delivery import (
    compute_newsletter_window,
    fail_newsletter_delivery,
    generate_newsletter,
    prepare_newsletter,
    send_newsletter,
)
from api.domains.newsletters.service.preferences import (
    UNSUBSCRIBE_TOKEN_AUDIENCE,
    InvalidUnsubscribeTokenError,
    compute_next_send_at,
    disable_newsletter,
    get_newsletter_preference,
    sign_unsubscribe_token,
    unsubscribe_newsletter,
    update_newsletter_preference,
    verify_unsubscribe_token,
)
from api.domains.newsletters.types import (
    NewsletterDeliveryItem,
    NewsletterPreferenceItem,
    SummaryCandidateItem,
    SummarySourceItem,
    SummaryTopicWithSourcesItem,
)
from infrastructure.models.newsletter import (
    NewsletterDeliveryStatus,
    NewsletterFrequency,
    Weekday,
)
from infrastructure.models.summary import SummaryKind, SummaryStatus
from tests.fakes import FakeEmailSender, use_email_sender

DAILY = NewsletterFrequency.DAILY
WEEKLY = NewsletterFrequency.WEEKLY
MONDAY, SUNDAY = Weekday.MONDAY, Weekday.SUNDAY


def utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=UTC)


@pytest.mark.parametrize(
    ("frequency", "send_hour", "weekday", "timezone", "after", "expected"),
    [
        pytest.param(
            DAILY,
            7,
            None,
            "Europe/Athens",
            utc(2026, 11, 8, 3, 0),
            utc(2026, 11, 8, 5, 0),
            id="daily-later-today",
        ),
        pytest.param(
            DAILY,
            7,
            None,
            "Europe/Athens",
            utc(2026, 11, 8, 6, 0),
            utc(2026, 11, 9, 5, 0),
            id="daily-hour-already-passed-today",
        ),
        pytest.param(
            DAILY,
            7,
            None,
            "Europe/Athens",
            utc(2026, 11, 8, 5, 0),
            utc(2026, 11, 9, 5, 0),
            id="daily-strictly-after-the-current-slot",
        ),
        pytest.param(
            DAILY,
            7,
            None,
            "America/New_York",
            utc(2026, 11, 8, 10, 0),
            utc(2026, 11, 8, 12, 0),
            id="daily-west-of-utc",
        ),
        pytest.param(
            DAILY,
            7,
            None,
            "Pacific/Auckland",
            utc(2026, 11, 8, 10, 0),
            utc(2026, 11, 8, 18, 0),
            id="daily-east-of-utc-local-date-is-already-tomorrow",
        ),
        pytest.param(
            DAILY,
            0,
            None,
            "UTC",
            utc(2026, 11, 8, 0, 0),
            utc(2026, 11, 9, 0, 0),
            id="daily-midnight-utc",
        ),
        pytest.param(
            WEEKLY,
            7,
            MONDAY,
            "Europe/Athens",
            utc(2026, 11, 8, 10, 0),
            utc(2026, 11, 9, 5, 0),
            id="weekly-next-monday",
        ),
        pytest.param(
            WEEKLY,
            20,
            SUNDAY,
            "Europe/Athens",
            utc(2026, 11, 8, 10, 0),
            utc(2026, 11, 8, 18, 0),
            id="weekly-later-today",
        ),
        pytest.param(
            WEEKLY,
            7,
            SUNDAY,
            "Europe/Athens",
            utc(2026, 11, 8, 10, 0),
            utc(2026, 11, 15, 5, 0),
            id="weekly-today-but-hour-passed-is-next-week",
        ),
        pytest.param(
            DAILY,
            3,
            None,
            "Europe/Athens",
            utc(2026, 3, 28, 23, 0),
            utc(2026, 3, 29, 1, 0),
            id="spring-forward-skipped-hour-is-the-next-valid-instant",
        ),
        pytest.param(
            DAILY,
            3,
            None,
            "Europe/Athens",
            utc(2026, 10, 24, 22, 0),
            utc(2026, 10, 25, 0, 0),
            id="fall-back-repeated-hour-is-the-first-occurrence",
        ),
    ],
)
def test_compute_next_send_at(frequency, send_hour, weekday, timezone, after, expected):
    result = compute_next_send_at(frequency, send_hour, weekday, timezone, after)

    assert result == expected
    assert result.tzinfo == UTC


def test_compute_next_send_at_is_always_on_the_hour():
    result = compute_next_send_at(
        DAILY, 7, None, "Asia/Kolkata", utc(2026, 11, 8, 0, 17)
    )

    # Kolkata is +05:30, so 07:00 local is 01:30 UTC.
    assert result == utc(2026, 11, 8, 1, 30)


def test_compute_next_send_at_rejects_weekly_without_a_weekday():
    with pytest.raises(ValueError):
        compute_next_send_at(WEEKLY, 7, None, "UTC", utc(2026, 11, 8, 0, 0))


@pytest.mark.parametrize(
    ("weekday", "expected_day"),
    [
        (Weekday.MONDAY, 9),
        (Weekday.TUESDAY, 10),
        (Weekday.WEDNESDAY, 11),
        (Weekday.THURSDAY, 12),
        (Weekday.FRIDAY, 13),
        (Weekday.SATURDAY, 14),
        (Weekday.SUNDAY, 15),
    ],
)
def test_compute_next_send_at_maps_every_weekday_to_its_calendar_day(
    weekday, expected_day
):
    # From Sunday 2026-11-08 12:00 UTC, with a 07:00 UTC slot already
    # passed today, each weekday's next slot falls on a distinct date.
    result = compute_next_send_at(WEEKLY, 7, weekday, "UTC", utc(2026, 11, 8, 12, 0))

    assert result == utc(2026, 11, expected_day, 7, 0)


async def test_update_newsletter_preference_stores_the_computed_next_send():
    now = utc(2026, 11, 8, 10, 0)
    with patch(
        "api.domains.newsletters.service.preferences.upsert_newsletter_preference",
        AsyncMock(return_value="stored-item"),
    ) as mock_upsert:
        result = await update_newsletter_preference(
            "user-id", WEEKLY, 7, MONDAY, "Europe/Athens", "db", now=now
        )

    assert result == "stored-item"
    mock_upsert.assert_awaited_once_with(
        "user-id",
        WEEKLY,
        7,
        MONDAY,
        "Europe/Athens",
        utc(2026, 11, 9, 5, 0),
        "db",
    )


async def test_update_newsletter_preference_defaults_now_to_the_current_time():
    before = datetime.now(UTC)
    with patch(
        "api.domains.newsletters.service.preferences.upsert_newsletter_preference",
        AsyncMock(),
    ) as mock_upsert:
        await update_newsletter_preference("user-id", DAILY, 7, None, "UTC", "db")

    next_send_at = mock_upsert.await_args.args[5]
    assert next_send_at > before
    assert (next_send_at.hour, next_send_at.minute) == (7, 0)


async def test_get_newsletter_preference_returns_the_stored_item():
    with patch(
        "api.domains.newsletters.service.preferences.select_newsletter_preference",
        AsyncMock(return_value="stored-item"),
    ) as mock_select:
        result = await get_newsletter_preference("user-id", "db")

    assert result == "stored-item"
    mock_select.assert_awaited_once_with("user-id", "db")


async def test_disable_newsletter_deletes_the_preference():
    with patch(
        "api.domains.newsletters.service.preferences.delete_newsletter_preference",
        AsyncMock(),
    ) as mock_delete:
        await disable_newsletter("user-id", "db")

    mock_delete.assert_awaited_once_with("user-id", "db")


SECRET = "unit-test-token-secret-at-least-32-bytes"


@pytest.fixture
def token_secret():
    """Unit tests have no TOKEN_SECRET env var, so the auth settings the
    token helpers read are patched in."""
    with patch(
        "api.domains.newsletters.service.preferences.get_auth_settings",
        return_value=SimpleNamespace(token_secret=SECRET),
    ):
        yield SECRET


def test_unsubscribe_token_round_trips_the_user_id(token_secret):
    user_id = uuid.uuid4()

    token = sign_unsubscribe_token(user_id)

    assert verify_unsubscribe_token(token) == user_id


def test_unsubscribe_token_never_expires(token_secret):
    token = sign_unsubscribe_token(uuid.uuid4())

    claims = jwt.decode(
        token, SECRET, algorithms=["HS256"], audience=UNSUBSCRIBE_TOKEN_AUDIENCE
    )

    assert "exp" not in claims


def test_unsubscribe_token_audience_is_the_purpose_string():
    assert UNSUBSCRIBE_TOKEN_AUDIENCE == "newsletter-unsubscribe"


def test_verify_rejects_a_tampered_token(token_secret):
    token = sign_unsubscribe_token(uuid.uuid4())
    header, payload, signature = token.split(".")
    tampered = f"{header}.{payload}.{signature[:-2]}xx"

    with pytest.raises(InvalidUnsubscribeTokenError):
        verify_unsubscribe_token(tampered)


def test_verify_rejects_a_token_signed_with_another_secret(token_secret):
    token = generate_jwt(
        {"sub": str(uuid.uuid4()), "aud": UNSUBSCRIBE_TOKEN_AUDIENCE},
        "some-other-secret-that-is-at-least-32-bytes",
    )

    with pytest.raises(InvalidUnsubscribeTokenError):
        verify_unsubscribe_token(token)


def test_verify_rejects_a_token_for_another_purpose(token_secret):
    """A fastapi-users email-verification token, signed with the same secret,
    must not unsubscribe anyone."""
    token = generate_jwt(
        {"sub": str(uuid.uuid4()), "aud": "fastapi-users:verify"}, SECRET
    )

    with pytest.raises(InvalidUnsubscribeTokenError):
        verify_unsubscribe_token(token)


def test_verify_rejects_a_token_whose_subject_is_not_a_uuid(token_secret):
    token = generate_jwt(
        {"sub": "not-a-uuid", "aud": UNSUBSCRIBE_TOKEN_AUDIENCE}, SECRET
    )

    with pytest.raises(InvalidUnsubscribeTokenError):
        verify_unsubscribe_token(token)


def test_verify_rejects_a_token_without_a_subject(token_secret):
    token = generate_jwt({"aud": UNSUBSCRIBE_TOKEN_AUDIENCE}, SECRET)

    with pytest.raises(InvalidUnsubscribeTokenError):
        verify_unsubscribe_token(token)


@pytest.mark.parametrize("garbage", ["", "not-a-jwt", "a.b.c"])
def test_verify_rejects_garbage(token_secret, garbage):
    with pytest.raises(InvalidUnsubscribeTokenError):
        verify_unsubscribe_token(garbage)


async def test_unsubscribe_newsletter_disables_the_tokens_user(token_secret):
    user_id = uuid.uuid4()
    db = AsyncMock()

    with patch(
        "api.domains.newsletters.service.preferences.delete_newsletter_preference",
        new_callable=AsyncMock,
    ) as delete:
        await unsubscribe_newsletter(sign_unsubscribe_token(user_id), db)

    delete.assert_awaited_once_with(user_id, db)


async def test_unsubscribe_newsletter_rejects_an_invalid_token_without_touching_the_db(
    token_secret,
):
    db = AsyncMock()

    with (
        patch(
            "api.domains.newsletters.service.preferences.delete_newsletter_preference",
            new_callable=AsyncMock,
        ) as delete,
        pytest.raises(InvalidUnsubscribeTokenError),
    ):
        await unsubscribe_newsletter("not-a-jwt", db)

    delete.assert_not_awaited()


SCHEDULED_FOR = datetime(2026, 11, 9, 5, 0, tzinfo=UTC)
READER_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
PENDING = NewsletterDeliveryStatus.PENDING
TOPICS_PAYLOAD = [{"tag_id": "tag-f1", "entry_ids": ["e1", "e2"]}]


def make_delivery(**overrides) -> NewsletterDeliveryItem:
    fields = {
        "id": "delivery-1",
        "user_id": READER_ID,
        "scheduled_for": SCHEDULED_FOR,
        "summary_id": None,
        "status": PENDING,
        "resend_id": None,
        "error": None,
        "created_at": SCHEDULED_FOR,
        "sent_at": None,
    }
    return NewsletterDeliveryItem(**(fields | overrides))


def make_preference(frequency=DAILY, weekday=None) -> NewsletterPreferenceItem:
    return NewsletterPreferenceItem(
        user_id=READER_ID,
        frequency=frequency,
        send_hour=7,
        weekday=weekday,
        timezone="Europe/Athens",
        next_send_at=SCHEDULED_FOR + timedelta(days=1),
        created_at=SCHEDULED_FOR,
        updated_at=SCHEDULED_FOR,
    )


def make_reader(is_verified=True, is_active=True):
    return SimpleNamespace(
        id=READER_ID,
        email="reader@example.com",
        is_verified=is_verified,
        is_active=is_active,
    )


def make_candidate() -> SummaryCandidateItem:
    return SummaryCandidateItem(
        item_key="group-1",
        tag_id="tag-f1",
        source_count=2,
        most_recent_date=SCHEDULED_FOR - timedelta(hours=1),
        entry_ids=["e1", "e2"],
    )


def make_topics() -> list[SummaryTopicWithSourcesItem]:
    return [
        SummaryTopicWithSourcesItem(
            position=0,
            tag_title="Formula 1",
            text="A race happened.",
            sources=[
                SummarySourceItem(
                    title="Win", url="https://example.com/win", source_name="Reuters"
                )
            ],
        )
    ]


@pytest.fixture
def deps():
    """Every collaborator of the delivery services, mocked. Defaults describe
    the happy path; each test overrides what it needs."""
    names = [
        "select_newsletter_delivery",
        "select_newsletter_preference",
        "get_user",
        "select_ranked_topic_candidates",
        "insert_summary",
        "update_newsletter_delivery_summary",
        "update_newsletter_delivery_outcome",
        "select_summary_status",
        "generate_summary_content",
        "select_summary_topics_with_sources",
        "select_summary_window",
    ]
    with ExitStack() as stack:
        mocks = {
            name: stack.enter_context(
                patch(
                    f"api.domains.newsletters.service.delivery.{name}",
                    new_callable=AsyncMock,
                )
            )
            for name in names
        }
        stack.enter_context(
            patch(
                "api.domains.newsletters.service.preferences.get_auth_settings",
                return_value=SimpleNamespace(token_secret=SECRET),
            )
        )
        stack.enter_context(
            patch(
                "api.domains.newsletters.service.delivery.get_email_settings",
                return_value=SimpleNamespace(frontend_url="https://keryx.app"),
            )
        )
        mocks["select_newsletter_delivery"].return_value = make_delivery()
        mocks["select_newsletter_preference"].return_value = make_preference()
        mocks["get_user"].return_value = make_reader()
        mocks["select_ranked_topic_candidates"].return_value = [make_candidate()]
        mocks["insert_summary"].return_value = SimpleNamespace(id="summary-1")
        mocks["select_summary_status"].return_value = SummaryStatus.COMPLETED
        mocks["select_summary_topics_with_sources"].return_value = make_topics()
        mocks["select_summary_window"].return_value = (
            SCHEDULED_FOR - timedelta(hours=24),
            SCHEDULED_FOR,
        )
        mocks["send_email"] = stack.enter_context(
            use_email_sender(FakeEmailSender("re_123"))
        ).send
        yield SimpleNamespace(**mocks)


def assert_outcome(deps, status, **kwargs):
    deps.update_newsletter_delivery_outcome.assert_awaited_once()
    call = deps.update_newsletter_delivery_outcome.await_args
    assert call.args[0] == "delivery-1"
    assert call.args[1] == status
    for key, value in kwargs.items():
        assert call.kwargs[key] == value


def test_daily_window_is_the_24_hours_before_the_send():
    assert compute_newsletter_window(DAILY, SCHEDULED_FOR) == (
        SCHEDULED_FOR - timedelta(hours=24),
        SCHEDULED_FOR,
    )


def test_weekly_window_is_the_7_days_before_the_send():
    assert compute_newsletter_window(WEEKLY, SCHEDULED_FOR) == (
        SCHEDULED_FOR - timedelta(days=7),
        SCHEDULED_FOR,
    )


async def test_prepare_inserts_a_newsletter_summary_and_returns_the_topics(deps):
    db = AsyncMock()

    prepared = await prepare_newsletter("delivery-1", db)

    window_start = SCHEDULED_FOR - timedelta(hours=24)
    deps.select_ranked_topic_candidates.assert_awaited_once_with(
        READER_ID, window_start, SCHEDULED_FOR, db
    )
    deps.insert_summary.assert_awaited_once_with(
        READER_ID, window_start, SCHEDULED_FOR, db, kind=SummaryKind.NEWSLETTER
    )
    deps.update_newsletter_delivery_summary.assert_awaited_once_with(
        "delivery-1", "summary-1", db
    )
    assert prepared == {"summary_id": "summary-1", "topics": TOPICS_PAYLOAD}
    deps.update_newsletter_delivery_outcome.assert_not_awaited()


async def test_prepare_uses_a_7_day_window_for_weekly(deps):
    deps.select_newsletter_preference.return_value = make_preference(WEEKLY, MONDAY)

    await prepare_newsletter("delivery-1", AsyncMock())

    args = deps.select_ranked_topic_candidates.await_args.args
    assert args[1:3] == (SCHEDULED_FOR - timedelta(days=7), SCHEDULED_FOR)


async def test_prepare_reuses_the_summary_on_a_retry(deps):
    deps.select_newsletter_delivery.return_value = make_delivery(summary_id="summary-0")

    prepared = await prepare_newsletter("delivery-1", AsyncMock())

    deps.insert_summary.assert_not_awaited()
    deps.update_newsletter_delivery_summary.assert_not_awaited()
    assert prepared["summary_id"] == "summary-0"


@pytest.mark.parametrize(
    "status",
    [
        NewsletterDeliveryStatus.SENT,
        NewsletterDeliveryStatus.SKIPPED,
        NewsletterDeliveryStatus.FAILED,
    ],
)
async def test_prepare_ignores_a_finished_delivery(deps, status):
    deps.select_newsletter_delivery.return_value = make_delivery(status=status)

    assert await prepare_newsletter("delivery-1", AsyncMock()) is None
    deps.insert_summary.assert_not_awaited()
    deps.update_newsletter_delivery_outcome.assert_not_awaited()


async def test_prepare_ignores_a_missing_delivery(deps):
    deps.select_newsletter_delivery.return_value = None

    assert await prepare_newsletter("delivery-1", AsyncMock()) is None
    deps.update_newsletter_delivery_outcome.assert_not_awaited()


async def test_prepare_skips_an_unverified_reader(deps):
    deps.get_user.return_value = make_reader(is_verified=False)

    assert await prepare_newsletter("delivery-1", AsyncMock()) is None
    assert_outcome(
        deps,
        NewsletterDeliveryStatus.SKIPPED,
        error="Email address is not verified",
    )
    deps.insert_summary.assert_not_awaited()


async def test_prepare_skips_an_inactive_reader(deps):
    deps.get_user.return_value = make_reader(is_active=False)

    assert await prepare_newsletter("delivery-1", AsyncMock()) is None

    assert_outcome(deps, NewsletterDeliveryStatus.SKIPPED, error="Account is inactive")
    deps.insert_summary.assert_not_awaited()


async def test_prepare_skips_when_the_newsletter_was_turned_off(deps):
    deps.select_newsletter_preference.return_value = None

    assert await prepare_newsletter("delivery-1", AsyncMock()) is None
    assert_outcome(
        deps, NewsletterDeliveryStatus.SKIPPED, error="Newsletter was turned off"
    )
    deps.insert_summary.assert_not_awaited()


async def test_prepare_skips_when_no_news_qualifies(deps):
    deps.select_ranked_topic_candidates.return_value = []

    assert await prepare_newsletter("delivery-1", AsyncMock()) is None
    assert_outcome(
        deps, NewsletterDeliveryStatus.SKIPPED, error="No news in the window"
    )
    deps.insert_summary.assert_not_awaited()


async def test_generate_writes_the_summary_and_is_ready_to_send(deps):
    deps.select_summary_status.side_effect = [
        SummaryStatus.PENDING,
        SummaryStatus.COMPLETED,
    ]
    db = AsyncMock()

    ready = await generate_newsletter("delivery-1", "summary-1", TOPICS_PAYLOAD, db)

    deps.generate_summary_content.assert_awaited_once_with(
        "summary-1", TOPICS_PAYLOAD, db
    )
    assert ready is True
    deps.update_newsletter_delivery_outcome.assert_not_awaited()


async def test_generate_does_not_rerun_the_llm_on_a_retry(deps):
    deps.select_summary_status.return_value = SummaryStatus.COMPLETED

    ready = await generate_newsletter(
        "delivery-1", "summary-1", TOPICS_PAYLOAD, AsyncMock()
    )

    deps.generate_summary_content.assert_not_awaited()
    assert ready is True


async def test_generate_fails_the_delivery_when_the_summary_failed(deps):
    deps.select_summary_status.side_effect = [
        SummaryStatus.PENDING,
        SummaryStatus.FAILED,
    ]

    ready = await generate_newsletter(
        "delivery-1", "summary-1", TOPICS_PAYLOAD, AsyncMock()
    )

    assert ready is False
    assert_outcome(
        deps, NewsletterDeliveryStatus.FAILED, error="Summary generation failed"
    )


async def test_generate_skips_when_the_summary_has_no_topics(deps):
    deps.select_summary_status.side_effect = [
        SummaryStatus.PENDING,
        SummaryStatus.COMPLETED,
    ]
    deps.select_summary_topics_with_sources.return_value = []

    ready = await generate_newsletter(
        "delivery-1", "summary-1", TOPICS_PAYLOAD, AsyncMock()
    )

    assert ready is False
    assert_outcome(
        deps, NewsletterDeliveryStatus.SKIPPED, error="Summary has no topics"
    )


async def test_send_emails_the_newsletter_and_marks_it_sent(deps):
    deps.select_newsletter_delivery.return_value = make_delivery(summary_id="summary-1")

    await send_newsletter("delivery-1", AsyncMock())

    deps.send_email.assert_awaited_once()
    call = deps.send_email.await_args
    assert call.kwargs["to"] == "reader@example.com"
    assert call.kwargs["subject"] == "Your daily Keryx briefing · Mon 9 Nov"
    assert "A race happened." in call.kwargs["html"]
    assert "A race happened." in call.kwargs["text"]
    assert call.kwargs["idempotency_key"] == "delivery-1"
    headers = call.kwargs["headers"]
    assert headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert headers["List-Unsubscribe"].startswith(
        "<https://keryx.app/api/newsletter/unsubscribe?token="
    )
    token = headers["List-Unsubscribe"].split("token=")[1].rstrip(">")
    assert verify_unsubscribe_token(token) == READER_ID
    assert (
        f"https://keryx.app/newsletter/unsubscribe?token={token}" in call.kwargs["html"]
    )
    assert (
        "https://keryx.app/settings/preferences?tab=newsletter" in call.kwargs["html"]
    )
    assert_outcome(deps, NewsletterDeliveryStatus.SENT, resend_id="re_123")


async def test_send_renders_the_subject_from_the_stored_window(deps):
    deps.select_newsletter_delivery.return_value = make_delivery(summary_id="summary-1")
    deps.select_summary_window.return_value = (
        utc(2026, 11, 7, 5, 0),
        utc(2026, 11, 8, 5, 0),
    )

    await send_newsletter("delivery-1", AsyncMock())

    deps.select_summary_window.assert_awaited_once()
    assert (
        deps.send_email.await_args.kwargs["subject"]
        == "Your daily Keryx briefing · Sun 8 Nov"
    )


async def test_send_fails_the_delivery_when_the_summary_is_missing(deps):
    deps.select_newsletter_delivery.return_value = make_delivery(summary_id="summary-1")
    deps.select_summary_window.return_value = None

    await send_newsletter("delivery-1", AsyncMock())

    deps.send_email.assert_not_awaited()
    assert_outcome(deps, NewsletterDeliveryStatus.FAILED, error="Summary is missing")


async def test_send_skips_when_the_newsletter_was_turned_off_meanwhile(deps):
    deps.select_newsletter_delivery.return_value = make_delivery(summary_id="summary-1")
    deps.select_newsletter_preference.return_value = None

    await send_newsletter("delivery-1", AsyncMock())

    deps.send_email.assert_not_awaited()
    assert_outcome(
        deps, NewsletterDeliveryStatus.SKIPPED, error="Newsletter was turned off"
    )


async def test_send_ignores_a_finished_delivery(deps):
    deps.select_newsletter_delivery.return_value = make_delivery(
        summary_id="summary-1", status=NewsletterDeliveryStatus.SENT
    )

    await send_newsletter("delivery-1", AsyncMock())

    deps.send_email.assert_not_awaited()
    deps.update_newsletter_delivery_outcome.assert_not_awaited()


async def test_send_lets_a_resend_error_propagate_for_a_retry(deps):
    deps.select_newsletter_delivery.return_value = make_delivery(summary_id="summary-1")
    deps.send_email.side_effect = RuntimeError("Resend is down")

    with pytest.raises(RuntimeError):
        await send_newsletter("delivery-1", AsyncMock())

    deps.update_newsletter_delivery_outcome.assert_not_awaited()


async def test_fail_records_the_error(deps):
    await fail_newsletter_delivery("delivery-1", "Resend is down", AsyncMock())

    assert_outcome(deps, NewsletterDeliveryStatus.FAILED, error="Resend is down")
