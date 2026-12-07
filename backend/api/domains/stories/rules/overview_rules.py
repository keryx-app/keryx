"""When a story needs a new overview and how its prompt and answer are read
(KER-282). Pure functions, no I/O.

The story overview is one Claude call per story that writes its TLDR: 2-3
sentences, one of background and then where the story stands now.

- A story needs a new overview when it has `OVERVIEW_MIN_UPDATES` or more
  updates and its update count differs from the count the last overview was
  written for (`overview_update_count`). That one check covers a new update,
  a merge and a re-split, and makes a retried step a no-op. An article that
  only joins an existing update doesn't change the count.
- Only a story with `TLDR_MIN_UPDATES` or more updates gets a TLDR. KER-283
  adds the title check to the same call, which is why the overview already
  runs from two updates.
- The prompt shows the story title and the update headlines oldest first:
  the first `FIRST_UPDATES` and the latest `LATEST_UPDATES`. An update with
  no headline yet shows a few of its article titles instead.
"""

from pydantic import BaseModel, field_validator

from api.domains.stories.types import OverviewContextItem, OverviewUpdateItem

OVERVIEW_MIN_UPDATES = 2
TLDR_MIN_UPDATES = 3

FIRST_UPDATES = 3
LATEST_UPDATES = 15
TITLES_PER_UPDATE = 3

MAX_TLDR_CHARS = 600


class StoryOverview(BaseModel):
    tldr: str

    @field_validator("tldr")
    @classmethod
    def _short_tldr(cls, value: str) -> str:
        # A ValueError here makes pydantic-ai ask the model to try again.
        value = " ".join(value.split())
        if not value:
            raise ValueError("The TLDR must not be empty")
        if len(value) > MAX_TLDR_CHARS:
            raise ValueError(f"The TLDR must be {MAX_TLDR_CHARS} characters or fewer")
        return value


def needs_overview(update_count: int, overview_update_count: int | None) -> bool:
    return (
        update_count >= OVERVIEW_MIN_UPDATES and update_count != overview_update_count
    )


def needs_tldr(update_count: int) -> bool:
    return update_count >= TLDR_MIN_UPDATES


def prompt_updates(
    updates: list[OverviewUpdateItem],
) -> tuple[list[OverviewUpdateItem], int, list[OverviewUpdateItem]]:
    """The updates the prompt shows (oldest first): the first ones, how many
    are left out in between, and the latest ones."""
    if len(updates) <= FIRST_UPDATES + LATEST_UPDATES:
        return updates, 0, []
    skipped = len(updates) - FIRST_UPDATES - LATEST_UPDATES
    return updates[:FIRST_UPDATES], skipped, updates[-LATEST_UPDATES:]


def _update_line(update: OverviewUpdateItem) -> list[str]:
    date = f"{update.first_entry_at:%Y-%m-%d}"
    if update.headline:
        return [f"- {date}: {update.headline}"]
    titles = update.article_titles[:TITLES_PER_UPDATE]
    if not titles:
        return []
    return [f"- {date}: {titles[0]}", *(f"    also: {title}" for title in titles[1:])]


def build_overview_prompt(context: OverviewContextItem) -> str:
    first, skipped, latest = prompt_updates(context.updates)
    lines = []
    if context.title:
        lines.append(f"Story title: {context.title}")
    lines.append("Updates, oldest first (date the update was first reported):")
    for update in first:
        lines.extend(_update_line(update))
    if skipped:
        lines.append(f"- ... {skipped} more updates ...")
    for update in latest:
        lines.extend(_update_line(update))
    return "\n".join(lines)
