"""How an oversized story's updates are regrouped (KER-291). Pure
functions, no I/O.

Before KER-290, matching chained unrelated events into one story. The split
(`api.domains.stories.service.split`) replays such a story's updates oldest
first. The first update seeds the main group. Each later update is put to
the same "same story?" call new articles get (`match_rules`): the update
plays the article (its headline, with a few article titles as the summary)
and the groups built so far play the candidate stories, each named by its
first update and showing its latest ones. The story's current title is
never shown, since a chained story's title has usually drifted too.

An update joins the oldest group Claude confirms, or starts a new group.
Groups never merge during the replay.
"""

from api.domains.stories.types import MatchCandidateItem, SplitUpdateItem

LATEST_PER_GROUP = 3
TITLE_HEADLINES = 10


def update_name(update: SplitUpdateItem) -> str:
    return update.headline or update.article_titles[0]


def update_summary(update: SplitUpdateItem) -> str:
    return "Articles: " + "; ".join(update.article_titles)


def group_candidate(key: int, group: list[SplitUpdateItem]) -> MatchCandidateItem:
    """Group `key` as a candidate story: named by its first update, with its
    latest updates newest first."""
    latest = [update_name(u) for u in reversed(group[-LATEST_PER_GROUP:])]
    return MatchCandidateItem(
        story_id=str(key), title=update_name(group[0]), update_headlines=latest
    )


def pick_group(confirmed: list[str]) -> int | None:
    """The oldest confirmed group (the lowest key), or `None`."""
    keys = [int(key) for key in confirmed]
    return min(keys) if keys else None


def title_headlines(group: list[SplitUpdateItem]) -> list[str]:
    """The update headlines a regrouped story's new title is written from:
    its first update and its latest ones, at most `TITLE_HEADLINES`."""
    names = [update_name(u) for u in group]
    if len(names) <= TITLE_HEADLINES:
        return names
    return [names[0], *names[-(TITLE_HEADLINES - 1) :]]
