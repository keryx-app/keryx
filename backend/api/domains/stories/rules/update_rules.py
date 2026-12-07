"""How a story's new articles are split into updates (KER-222). Pure
functions, no I/O.

After story matching, every story that got new articles in an ingest run and
also holds earlier ones gets one Claude call (`api.domains.stories.service.updates`).
The call sees the story's updates that hold earlier articles, oldest first
and labelled `U1`, `U2`, ..., and the new articles, numbered from 1. For each
article it answers either an existing update's label (more coverage of that
development) or a new update's key (`N1`, `N2`, ...: a new development),
with a headline for each new update and, when asked, a title for the story.

`plan_assignment` turns that answer into changes, defensively:

- An article whose answer is missing, unknown or repeated stays where it is
  (the update story matching put it in). Only its first answer counts.
- An article assigned to the update it's already in doesn't move.
- A new update with no articles is dropped. One with a blank headline takes
  its earliest article's title. Headlines are trimmed to
  `MAX_HEADLINE_CHARS`.
- A new update's tag is its earliest tagged article's tag. A new update
  whose articles all lost their tag is dropped, and they stay put.
- The story title is set only when the story has none and will hold at least
  two updates afterwards. Once set it's never rewritten here; the story
  overview may revise it later (KER-283).
"""

from dataclasses import dataclass, field

from pydantic import BaseModel

from api.domains.stories.types import StoryAssignmentContextItem

MAX_HEADLINE_CHARS = 120
EXCERPT_CHARS = 300
TITLES_PER_UPDATE = 3


class ArticleAssignment(BaseModel):
    article: int
    update: str


class NewUpdate(BaseModel):
    key: str
    headline: str


class StoryUpdateDecision(BaseModel):
    assignments: list[ArticleAssignment]
    new_updates: list[NewUpdate] = []
    story_title: str | None = None


@dataclass
class CreatedUpdate:
    headline: str
    entry_ids: list[str]
    tag_id: str


@dataclass
class AssignmentPlan:
    # Existing update id -> articles moving into it.
    moves: dict[str, list[str]] = field(default_factory=dict)
    creates: list[CreatedUpdate] = field(default_factory=list)
    story_title: str | None = None

    @property
    def is_empty(self) -> bool:
        return not self.moves and not self.creates and self.story_title is None


def needs_story_title(context: StoryAssignmentContextItem) -> bool:
    return context.title is None


def build_assignment_prompt(context: StoryAssignmentContextItem) -> str:
    lines = ["Existing updates (oldest first):"]
    for index, update in enumerate(context.updates, start=1):
        name = update.headline or update.article_titles[0]
        lines.append(f"U{index} ({update.latest_entry_at:%Y-%m-%d}): {name}")
        lines.extend(
            f"  - {title}" for title in update.article_titles[:TITLES_PER_UPDATE]
        )
    lines.append("")
    lines.append("New articles:")
    for index, article in enumerate(context.articles, start=1):
        lines.append(
            f"{index}. [{article.source_name}, {article.date:%Y-%m-%d}] {article.title}"
        )
        excerpt = (article.content or "").strip()[:EXCERPT_CHARS]
        if excerpt:
            lines.append(f"   {excerpt}")
    lines.append("")
    if needs_story_title(context):
        lines.append(
            "The story has no title yet. If it will have two or more updates "
            "after your answer, write story_title."
        )
    else:
        lines.append(f"Story title: {context.title}. Leave story_title empty.")
    return "\n".join(lines)


def plan_assignment(
    context: StoryAssignmentContextItem, decision: StoryUpdateDecision
) -> AssignmentPlan:
    labels = {f"U{i}": u.id for i, u in enumerate(context.updates, start=1)}
    headlines = {
        new.key.strip(): new.headline.strip()[:MAX_HEADLINE_CHARS]
        for new in decision.new_updates
    }
    articles = dict(enumerate(context.articles, start=1))

    answered: set[int] = set()
    chosen: dict[int, str] = {}
    for assignment in decision.assignments:
        target = assignment.update.strip()
        if assignment.article in answered:
            continue
        answered.add(assignment.article)
        if assignment.article in articles and (target in labels or target in headlines):
            chosen[assignment.article] = target

    plan = AssignmentPlan()
    new_members: dict[str, list[int]] = {}
    for index in sorted(chosen):
        target = chosen[index]
        article = articles[index]
        if target in labels:
            if labels[target] != article.story_update_id:
                plan.moves.setdefault(labels[target], []).append(article.id)
        else:
            new_members.setdefault(target, []).append(index)

    for key, indexes in new_members.items():
        members = [articles[i] for i in indexes]
        tag_id = next((a.tag_id for a in members if a.tag_id), None)
        if tag_id is None:
            continue
        plan.creates.append(
            CreatedUpdate(
                headline=headlines[key] or members[0].title[:MAX_HEADLINE_CHARS],
                entry_ids=[a.id for a in members],
                tag_id=tag_id,
            )
        )

    title = (decision.story_title or "").strip()[:MAX_HEADLINE_CHARS]
    update_count = len(context.updates) + len(plan.creates)
    if title and needs_story_title(context) and update_count >= 2:
        plan.story_title = title
    return plan
