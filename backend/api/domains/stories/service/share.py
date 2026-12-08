"""Share pages (KER-277): `GET /s/{story_id}`.

Messaging apps (WhatsApp, Signal, Telegram, iMessage, Slack) build a link
preview from a page's Open Graph tags, and none of them run JavaScript, so
the React app can't provide those tags. The share page is a small HTML page
from the backend that carries them and then sends the visitor on to the
story in the app.

- Title: the story page's title. Description: the story's TLDR (KER-287),
  else the newest update's summary, else its headline, then how many
  updates and sources the story has. A TLDR may run to
  `MAX_TLDR_DESCRIPTION_TEXT`, so its "where things stand" sentence isn't
  cut off; the other texts to `MAX_DESCRIPTION_TEXT`.
- The image is one fixed branded image the frontend serves.
- Nobody needs to be signed in: preview fetchers never are. A signed-out
  person who follows the link lands on the app's sign-in page.
- A story that doesn't exist (never did, or was merged into another) is
  not found.
- Rendering is pure (callers pass in everything the template needs), so
  it's unit-testable without a database or settings.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from sqlalchemy.ext.asyncio import AsyncSession

from api.domains.stories.crud.views import select_story_page
from api.domains.stories.service.pages import StoryPage, assemble_story_page

_TEMPLATES_DIR = Path(__file__).resolve().parents[3] / "templates" / "share"

_env = Environment(
    loader=FileSystemLoader(_TEMPLATES_DIR),
    autoescape=select_autoescape(["html"]),
    undefined=StrictUndefined,
)

SITE_NAME = "Keryx"
OG_IMAGE_PATH = "/og-image.png"
MAX_DESCRIPTION_TEXT = 160
MAX_TLDR_DESCRIPTION_TEXT = 300
FALLBACK_TITLE = "A story on Keryx"


@dataclass(frozen=True)
class StoryShareCard:
    story_id: str
    title: str
    description: str


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _clip(text: str, limit: int) -> str:
    """`text` cut to at most `limit` characters at a word boundary, with an
    ellipsis when it was cut."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:.-")
    return f"{cut}…"


def build_share_card(story: StoryPage) -> StoryShareCard:
    """The preview's title and description. See the module docstring."""
    counts = (
        f"{_plural(story.update_count, 'update')} from "
        f"{_plural(story.publisher_count, 'source')}"
    )
    latest = story.updates[-1] if story.updates else None
    if story.tldr:
        text = _clip(story.tldr, MAX_TLDR_DESCRIPTION_TEXT)
    elif latest:
        text = _clip(latest.summary or latest.headline, MAX_DESCRIPTION_TEXT)
    else:
        text = None
    description = f"{text} · {counts}" if text else counts
    return StoryShareCard(
        story_id=story.id,
        title=story.title or FALLBACK_TITLE,
        description=description,
    )


def render_story_share_page(card: StoryShareCard, *, frontend_url: str) -> str:
    """The share page's HTML: preview tags (with absolute URLs, which link
    previews need), then a redirect to the story."""
    base = frontend_url.rstrip("/")
    return _env.get_template("story.html").render(
        site_name=SITE_NAME,
        title=card.title,
        description=card.description,
        share_url=f"{base}/s/{card.story_id}",
        # Relative, so the redirect stays on whichever host served the page.
        story_url=f"/stories/{card.story_id}",
        image_url=f"{base}{OG_IMAGE_PATH}",
    )


def render_share_not_found_page() -> str:
    """The page for a story that doesn't exist, with a link to the app."""
    return _env.get_template("not_found.html").render(site_name=SITE_NAME)


async def get_story_share_card(
    story_id: str, db: AsyncSession, *, now: datetime | None = None
) -> StoryShareCard | None:
    """The story's preview, or `None` when there's no such story. Reads
    only: unlike the story page, it doesn't ask for missing summaries."""
    page = await select_story_page(story_id, db)
    if page is None:
        return None
    story, _ = assemble_story_page(page, set(), now or datetime.now(UTC))
    return build_share_card(story)
