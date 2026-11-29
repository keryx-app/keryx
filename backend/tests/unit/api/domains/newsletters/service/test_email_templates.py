"""Unit tests for the transactional email templates
(api/domains/newsletters/service/email_templates.py). Rendering is pure, so no mocks are
needed."""

from datetime import UTC, datetime

from api.domains.newsletters.service.email_templates import (
    NewsletterArticle,
    NewsletterTopic,
    render_new_account_email,
    render_newsletter_email,
    render_password_reset_email,
    render_verification_email,
)
from infrastructure.models.newsletter import NewsletterFrequency

VERIFY_URL = "https://keryx.app/auth/verify?token=abc.def-ghi_jkl"
RESET_URL = "https://keryx.app/auth/reset-password?token=abc.def-ghi_jkl"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _verification(to: str = "maria@example.com"):
    return render_verification_email(to=to, verify_url=VERIFY_URL)


def _reset(to: str = "maria@example.com"):
    return render_password_reset_email(to=to, reset_url=RESET_URL)


def test_verification_email_subject():
    assert _verification().subject == "Confirm your email address for Keryx"


def test_verification_email_html_contents():
    html = _verification().html

    assert f'href="{VERIFY_URL}"' in html
    assert "Verify email address" in html
    assert "Confirm your email address" in html
    assert "maria@example.com" in html
    assert "One click to finish setting up your Keryx account." in html
    assert 'src="cid:keryx-logo"' in html
    assert "This link expires in 1 hour." in html
    assert "didn't create a Keryx account" in html


def test_verification_email_text_contents():
    text = _verification().text

    assert VERIFY_URL in text
    assert "maria@example.com" in text
    assert "This link expires in 1 hour." in text
    assert "<" not in text


def test_password_reset_email_subject():
    assert _reset().subject == "Reset your Keryx password"


def test_password_reset_email_html_contents():
    html = _reset().html

    assert f'href="{RESET_URL}"' in html
    assert "Reset password" in html
    assert "Reset your password" in html
    assert "maria@example.com" in html
    assert "Use this link to choose a new password. It expires in 1 hour." in html
    assert 'src="cid:keryx-logo"' in html
    assert "Your password will stay the same." in html


def test_password_reset_email_text_contents():
    text = _reset().text

    assert RESET_URL in text
    assert "maria@example.com" in text
    assert "Your password will stay the same." in text
    assert "<" not in text


def test_first_token_in_html_is_inside_the_button_href():
    # The integration tests read the token this way; keep it working.
    for rendered, url in ((_verification(), VERIFY_URL), (_reset(), RESET_URL)):
        token = rendered.html.split("token=")[1].split('"')[0]
        assert token == url.split("token=")[1]


def test_html_escapes_the_recipient_address():
    html = _verification(to="a<b>@example.com").html

    assert "a&lt;b&gt;@example.com" in html
    assert "a<b>@example.com" not in html


def test_no_click_here_link_text():
    for rendered in (_verification(), _reset()):
        assert "click here" not in rendered.html.lower()
        assert "click here" not in rendered.text.lower()


def test_logo_is_attached_as_an_inline_image():
    # Embedded rather than linked, so it shows whichever environment sent the
    # email (a hosted URL breaks for anything sent from a local stack).
    for rendered in (_verification(), _reset()):
        (logo,) = rendered.inline_images
        assert logo.content_id == "keryx-logo"
        assert logo.filename == "keryx-logo.png"
        assert logo.content.startswith(PNG_SIGNATURE)


UNSUBSCRIBE_URL = "https://keryx.app/newsletter/unsubscribe?token=abc.def-ghi"
MANAGE_URL = "https://keryx.app/settings/preferences?tab=newsletter"
APP_URL = "https://keryx.app"

TOPICS = (
    NewsletterTopic(
        title="Formula 1",
        text="Verstappen won <again> in Brazil.",
        articles=(
            NewsletterArticle(
                title="Verstappen wins in São Paulo",
                url="https://example.com/f1-win",
                source="Reuters",
            ),
            NewsletterArticle(
                title="Red Bull celebrates",
                url="https://example.com/f1-party",
                source="BBC",
            ),
        ),
    ),
    NewsletterTopic(
        title="Elections",
        text="Votes were counted.",
        articles=(
            NewsletterArticle(
                title="Results are in",
                url="https://example.com/votes",
                source="AP",
            ),
        ),
    ),
)


def _newsletter(
    frequency=NewsletterFrequency.DAILY,
    window_start=datetime(2026, 11, 7, 5, 0, tzinfo=UTC),
    window_end=datetime(2026, 11, 8, 5, 0, tzinfo=UTC),
    timezone="Europe/Athens",
):
    return render_newsletter_email(
        to="maria@example.com",
        frequency=frequency,
        window_start=window_start,
        window_end=window_end,
        timezone=timezone,
        topics=TOPICS,
        unsubscribe_url=UNSUBSCRIBE_URL,
        manage_url=MANAGE_URL,
        app_url=APP_URL,
    )


def test_daily_newsletter_subject_uses_the_local_send_date():
    assert _newsletter().subject == "Your daily Keryx briefing · Sun 8 Nov"


def test_daily_newsletter_subject_is_in_the_readers_timezone():
    # 23:00 UTC on Sat 7 Nov is already Sun 8 Nov in Athens (UTC+2).
    email = _newsletter(
        window_start=datetime(2026, 11, 6, 23, 0, tzinfo=UTC),
        window_end=datetime(2026, 11, 7, 23, 0, tzinfo=UTC),
    )

    assert email.subject == "Your daily Keryx briefing · Sun 8 Nov"


def test_weekly_newsletter_subject_shows_the_days_it_covers():
    email = _newsletter(
        frequency=NewsletterFrequency.WEEKLY,
        window_start=datetime(2026, 11, 3, 5, 0, tzinfo=UTC),
        window_end=datetime(2026, 11, 10, 5, 0, tzinfo=UTC),
    )

    assert email.subject == "Your weekly Keryx briefing · 3–9 Nov"


def test_weekly_newsletter_subject_across_two_months():
    email = _newsletter(
        frequency=NewsletterFrequency.WEEKLY,
        window_start=datetime(2026, 10, 27, 5, 0, tzinfo=UTC),
        window_end=datetime(2026, 11, 3, 5, 0, tzinfo=UTC),
    )

    assert email.subject == "Your weekly Keryx briefing · 27 Oct–2 Nov"


def test_newsletter_html_has_one_block_per_topic_with_linked_sources():
    html = _newsletter().html

    assert html.index("Formula 1") < html.index("Elections")
    assert 'href="https://example.com/f1-win"' in html
    assert "Verstappen wins in São Paulo" in html
    assert "Reuters" in html
    assert 'href="https://example.com/votes"' in html


def test_newsletter_html_escapes_topic_text():
    html = _newsletter().html

    assert "&lt;again&gt;" in html
    assert "<again>" not in html


def test_newsletter_html_has_the_button_and_footer_links():
    html = _newsletter().html

    assert f'href="{APP_URL}"' in html
    assert "Open Keryx" in html
    assert f'href="{MANAGE_URL}"' in html
    assert "Manage newsletter" in html
    assert f'href="{UNSUBSCRIBE_URL}"' in html
    assert "Unsubscribe" in html


def test_newsletter_text_has_every_topic_source_and_link():
    text = _newsletter().text

    assert "Formula 1" in text
    assert "Verstappen won <again> in Brazil." in text
    assert "https://example.com/f1-win" in text
    assert "Reuters" in text
    assert "Elections" in text
    assert f"Open Keryx: {APP_URL}" in text
    assert f"Manage newsletter: {MANAGE_URL}" in text
    assert f"Unsubscribe: {UNSUBSCRIBE_URL}" in text


def test_newsletter_embeds_the_logo_inline():
    email = _newsletter()

    assert 'src="cid:keryx-logo"' in email.html
    assert [image.content_id for image in email.inline_images] == ["keryx-logo"]


ADMIN_URL = "https://keryx.app/admin"
REGISTERED_AT = datetime(2026, 11, 29, 14, 5, tzinfo=UTC)


def _new_account():
    return render_new_account_email(
        email="maria@example.com",
        user_id="0b7c9f1e-1234-4abc-9def-0123456789ab",
        registered_at=REGISTERED_AT,
        admin_url=ADMIN_URL,
    )


def test_new_account_email_subject_names_the_new_user():
    assert _new_account().subject == "New Keryx account: maria@example.com"


def test_new_account_email_html_contents():
    html = _new_account().html

    assert "New account created" in html
    assert "maria@example.com" in html
    assert "0b7c9f1e-1234-4abc-9def-0123456789ab" in html
    assert "29 Nov 2026, 14:05 UTC" in html
    assert f'href="{ADMIN_URL}"' in html
    assert 'src="cid:keryx-logo"' in html


def test_new_account_email_text_contents():
    text = _new_account().text

    assert "maria@example.com" in text
    assert "0b7c9f1e-1234-4abc-9def-0123456789ab" in text
    assert "29 Nov 2026, 14:05 UTC" in text
    assert ADMIN_URL in text
    assert "<" not in text


def test_new_account_email_escapes_the_user_email_in_html():
    html = render_new_account_email(
        email="<script>@example.com",
        user_id="id",
        registered_at=REGISTERED_AT,
        admin_url=ADMIN_URL,
    ).html

    assert "<script>" not in html
    assert "&lt;script&gt;@example.com" in html
