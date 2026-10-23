"""Renders Keryx's transactional emails from the Jinja2 templates in
`api/templates/email/`. Each email has an HTML body (email-safe markup:
tables and inline styles) and a plain-text body; sending both helps
deliverability. Rendering is pure -- callers pass in everything the
templates need -- so it is unit-testable without settings or mocks."""

from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates" / "email"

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


def _render(
    template: str,
    *,
    subject: str,
    preheader: str,
    to: str,
    action_url: str,
    frontend_url: str,
) -> RenderedEmail:
    context = {
        "subject": subject,
        "preheader": preheader,
        "to": to,
        "action_url": action_url,
        "logo_url": f"{frontend_url}/email/logo.png",
    }
    return RenderedEmail(
        subject=subject,
        html=_env.get_template(f"{template}.html").render(context),
        text=_env.get_template(f"{template}.txt").render(context),
    )


def render_verification_email(
    *, to: str, verify_url: str, frontend_url: str
) -> RenderedEmail:
    return _render(
        "verify_email",
        subject="Confirm your email address for Keryx",
        preheader="One click to finish setting up your Keryx account.",
        to=to,
        action_url=verify_url,
        frontend_url=frontend_url,
    )


def render_password_reset_email(
    *, to: str, reset_url: str, frontend_url: str
) -> RenderedEmail:
    return _render(
        "reset_password",
        subject="Reset your Keryx password",
        preheader="Use this link to choose a new password. It expires in 1 hour.",
        to=to,
        action_url=reset_url,
        frontend_url=frontend_url,
    )
