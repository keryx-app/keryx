"""Renders Keryx's transactional emails from the Jinja2 templates in
`api/templates/email/`. Each email has an HTML body (email-safe markup:
tables and inline styles) and a plain-text body; sending both helps
deliverability. Rendering is pure -- callers pass in everything the
templates need -- so it is unit-testable without settings or mocks.

The logo is attached as an inline image (`cid:`) rather than linked by
URL: a hosted image only loads when the sending environment has a public
frontend serving it, so it shows broken in mail sent from a local stack."""

from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from api.services.email import InlineImage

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


def _render(
    template: str,
    *,
    subject: str,
    preheader: str,
    to: str,
    action_url: str,
) -> RenderedEmail:
    context = {
        "subject": subject,
        "preheader": preheader,
        "to": to,
        "action_url": action_url,
        "logo_src": f"cid:{_LOGO.content_id}",
    }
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
