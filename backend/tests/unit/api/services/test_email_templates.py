"""Unit tests for the transactional email templates
(api/services/email_templates.py). Rendering is pure, so no mocks are needed."""

from api.services.email_templates import (
    render_password_reset_email,
    render_verification_email,
)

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
