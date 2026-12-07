"""When a story needs a new overview and how its prompt and answer are read
(KER-282, KER-283). Pure functions, no I/O.

The story overview is one Claude call per story that writes its TLDR (2-3
sentences, one of background and then where the story stands now) and
checks whether its title still fits.

- A story needs a new overview when it has `OVERVIEW_MIN_UPDATES` or more
  updates and its update count differs from the count the last overview was
  written for (`overview_update_count`). That one check covers a new update,
  a merge and a re-split, and makes a retried step a no-op. An article that
  only joins an existing update doesn't change the count.
- Only a story with `TLDR_MIN_UPDATES` or more updates gets a TLDR.
- The title is checked only when the story has one and it wasn't written in
  the last `TITLE_COOLDOWN` (`title_in_cooldown`). During the cooldown the
  call isn't asked about it at all.
- Titles change rarely. The model answers `keep` or one of the reasons a
  title is out of date (`subject_changed`, `scope_changed`, `misleading`),
  with a new title. `accepted_title` takes the new title only with such a
  reason, and drops one that is nearly the same as the current title
  (`is_near_duplicate`): that is a rewording, not a correction.
- The call is asked only for what the story needs (`overview_output_type`),
  so a TLDR-only or title-only answer can't leave the other part out.
- The prompt shows the story title and the update headlines oldest first:
  the first `FIRST_UPDATES` and the latest `LATEST_UPDATES`. An update with
  no headline yet shows a few of its article titles instead. It ends with
  the tasks asked.
"""

import re
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, field_validator, model_validator

from api.domains.stories.types import OverviewContextItem, OverviewUpdateItem

OVERVIEW_MIN_UPDATES = 2
TLDR_MIN_UPDATES = 3

FIRST_UPDATES = 3
LATEST_UPDATES = 15
TITLES_PER_UPDATE = 3

MAX_TLDR_CHARS = 600

TITLE_COOLDOWN = timedelta(hours=24)
MAX_TITLE_CHARS = 120
NEAR_DUPLICATE_OVERLAP = 0.75
"""Two titles whose words overlap this much (shared words over all words,
ignoring case, punctuation and a possessive 's) are the same title."""

TitleVerdict = Literal["keep", "subject_changed", "scope_changed", "misleading"]


class TldrAnswer(BaseModel):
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


class TitleAnswer(BaseModel):
    title_verdict: TitleVerdict
    title: str | None = None

    @model_validator(mode="after")
    def _title_with_a_reason(self) -> "TitleAnswer":
        if self.title_verdict != "keep" and not (self.title and self.title.strip()):
            raise ValueError("Give the new title when title_verdict isn't keep")
        return self


class StoryOverview(TitleAnswer, TldrAnswer):
    """The answer when both the TLDR and the title check are asked."""


def overview_output_type(*, ask_title: bool, ask_tldr: bool) -> type[BaseModel]:
    """What the call must answer: only the parts it was asked for."""
    if ask_title and ask_tldr:
        return StoryOverview
    if ask_title:
        return TitleAnswer
    return TldrAnswer


def needs_overview(update_count: int, overview_update_count: int | None) -> bool:
    return (
        update_count >= OVERVIEW_MIN_UPDATES and update_count != overview_update_count
    )


def needs_tldr(update_count: int) -> bool:
    return update_count >= TLDR_MIN_UPDATES


def title_in_cooldown(title_updated_at: datetime | None, now: datetime) -> bool:
    return title_updated_at is not None and now - title_updated_at < TITLE_COOLDOWN


def needs_title_check(
    title: str | None, title_updated_at: datetime | None, now: datetime
) -> bool:
    return title is not None and not title_in_cooldown(title_updated_at, now)


def _title_words(title: str) -> set[str]:
    title = re.sub(r"['’]s\b", "", title.casefold())
    return set(re.findall(r"\w+", title))


def is_near_duplicate(current: str, new: str) -> bool:
    current_words, new_words = _title_words(current), _title_words(new)
    if not current_words or not new_words:
        return current_words == new_words
    shared = len(current_words & new_words)
    return shared / len(current_words | new_words) >= NEAR_DUPLICATE_OVERLAP


def clean_title(title: str) -> str:
    return " ".join(title.strip().strip("\"'“”‘’").split())[:MAX_TITLE_CHARS]


def accepted_title(answer: TitleAnswer, current: str) -> str | None:
    """The answer's new title, or `None` when the title stays: the verdict
    is `keep`, the title is blank, or it's nearly the current one."""
    if answer.title_verdict == "keep" or not answer.title:
        return None
    title = clean_title(answer.title)
    if not title or is_near_duplicate(current, title):
        return None
    return title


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


def build_overview_prompt(
    context: OverviewContextItem, *, ask_title: bool, ask_tldr: bool
) -> str:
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
    lines.append("")
    if ask_title:
        lines.append(
            "Check the story title: answer title_verdict, and a new title only "
            "when the verdict isn't keep."
        )
    if ask_tldr:
        lines.append("Write the TLDR.")
    return "\n".join(lines)
