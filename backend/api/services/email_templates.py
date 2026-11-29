"""Renders Keryx's transactional emails from the Jinja2 templates in
`api/templates/email/`. Each email has an HTML body (email-safe markup:
tables and inline styles) and a plain-text body; sending both helps
deliverability. Rendering is pure -- callers pass in everything the
templates need -- so it is unit-testable without settings or mocks.

The logo is attached as an inline image (`cid:`) rather than linked by
URL: a hosted image only loads when the sending environment has a public
frontend serving it, so it shows broken in mail sent from a local stack."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from api.services.email import InlineImage
from infrastructure.models.newsletter import NewsletterFrequency

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates" / "email"

_LOGO = InlineImage(
    content_id="keryx-logo",
    filename="keryx-logo.png",
    content=(_TEMPLATES_DIR / "logo.png").read_bytes(),
)

# Autoescape only the .html templates: the .txt ones are plain text, where
# HTML entities would show up literally.
_env = Environment(
    loader=FileSystemLoader(_TEMPLATES_DIR),
    autoescape=select_autoescape(["html"]),
    undefined=StrictUndefined,
    keep_trailing_newline=True,
)


@dataclass(frozen=True)
class RenderedEmail:
    subject: str
    html: str
    text: str
    inline_images: tuple[InlineImage, ...]


def _render(template: str, *, subject: str, **context: object) -> RenderedEmail:
    context = {"subject": subject, "logo_src": f"cid:{_LOGO.content_id}", **context}
    return RenderedEmail(
        subject=subject,
        html=_env.get_template(f"{template}.html").render(context),
        text=_env.get_template(f"{template}.txt").render(context),
        inline_images=(_LOGO,),
    )


def render_verification_email(*, to: str, verify_url: str) -> RenderedEmail:
    return _render(
        "verify_email",
        subject="Confirm your email address for Keryx",
        preheader="One click to finish setting up your Keryx account.",
        to=to,
        action_url=verify_url,
    )


def render_password_reset_email(*, to: str, reset_url: str) -> RenderedEmail:
    return _render(
        "reset_password",
        subject="Reset your Keryx password",
        preheader="Use this link to choose a new password. It expires in 1 hour.",
        to=to,
        action_url=reset_url,
    )


def render_new_account_email(
    *, email: str, user_id: str, registered_at: datetime, admin_url: str
) -> RenderedEmail:
    """The admin's notice that someone created an account. `registered_at`
    is shown in UTC so it reads the same wherever the admin is."""
    return _render(
        "new_account",
        subject=f"New Keryx account: {email}",
        preheader=f"{email} just signed up for Keryx.",
        email=email,
        user_id=user_id,
        registered_at=registered_at.astimezone(UTC).strftime("%d %b %Y, %H:%M UTC"),
        action_url=admin_url,
    )


@dataclass(frozen=True)
class NewsletterArticle:
    title: str
    url: str
    source: str


@dataclass(frozen=True)
class NewsletterTopic:
    title: str
    text: str
    articles: tuple[NewsletterArticle, ...]


def _day_label(day: date) -> str:
    """`Sat 8 Nov`. Built by hand so it doesn't depend on the locale or on
    `%-d`, which isn't portable."""
    return f"{day:%a} {day.day} {day:%b}"


def _range_label(first: date, last: date) -> str:
    """`3–9 Nov`, or `27 Oct–2 Nov` across a month boundary."""
    if (first.year, first.month) == (last.year, last.month):
        return f"{first.day}–{last.day} {last:%b}"
    return f"{first.day} {first:%b}–{last.day} {last:%b}"


def render_newsletter_email(
    *,
    to: str,
    frequency: NewsletterFrequency,
    window_start: datetime,
    window_end: datetime,
    timezone: str,
    topics: Sequence[NewsletterTopic],
    unsubscribe_url: str,
    manage_url: str,
    app_url: str,
) -> RenderedEmail:
    """The daily or weekly newsletter. Dates are shown in the reader's
    `timezone`: a daily email is labelled with its send date, a weekly one
    with the seven days its window covers (its last day is the day before
    the send)."""
    zone = ZoneInfo(timezone)
    start_day = window_start.astimezone(zone).date()
    end_day = window_end.astimezone(zone).date()
    if frequency == NewsletterFrequency.DAILY:
        label = _day_label(end_day)
        intro = "The top stories from the last 24 hours in the topics you follow."
    else:
        label = _range_label(start_day, end_day - timedelta(days=1))
        intro = "The top stories from the past week in the topics you follow."
    return _render(
        "newsletter",
        subject=f"Your {frequency.value} Keryx briefing · {label}",
        preheader=", ".join(topic.title for topic in topics),
        heading=f"Your {frequency.value} briefing",
        intro=intro,
        to=to,
        frequency=frequency.value,
        topics=topics,
        unsubscribe_url=unsubscribe_url,
        manage_url=manage_url,
        app_url=app_url,
    )
