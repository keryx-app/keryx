"""What story chat tells the model about a story (KER-304).

- Articles are referred to as `a1`, `a2`, ... in the order the story lists
  them (updates oldest first, articles newest first within each). The model
  cites and reads articles by these refs, never by id.
- The dossier is the cached part of the prompt: the story's title, topics,
  regions and TLDR, then each update with its date, headline, summary and
  articles (ref, publisher, date, title, and whether it's paywalled or has
  no text to read). It stays within `DOSSIER_BUDGET_CHARS`: when it would
  not, the oldest updates list their articles by ref only, oldest first,
  and as a last resort the text is cut.
- Article texts: when a story has `SMALL_STORY_TEXTS` or fewer articles
  with text, all of them go in the prompt. Otherwise the `PRESELECT_COUNT`
  closest to the question by embedding, or the newest when there's no
  question embedding (Voyage failed). Each text is clipped to
  `ARTICLE_TEXT_CHARS`.

Sizes are in characters, about four to a token.
"""

from api.domains.stories.types import StoryChatArticle, StoryChatContext
from api.platform.embeddings import cosine_similarity

DOSSIER_BUDGET_CHARS = 24_000
ARTICLE_TEXT_CHARS = 6_000
SMALL_STORY_TEXTS = 6
PRESELECT_COUNT = 3


def article_refs(context: StoryChatContext) -> dict[str, StoryChatArticle]:
    """Each article of the story under its ref, `a1` first."""
    return {f"a{i}": article for i, article in enumerate(context.articles, start=1)}


def _ref_of(refs: dict[str, StoryChatArticle]) -> dict[str, str]:
    return {article.id: ref for ref, article in refs.items()}


def _article_line(ref: str, article: StoryChatArticle) -> str:
    notes = []
    if article.is_paywalled:
        notes.append("paywalled")
    if not article.has_text:
        notes.append("headline only")
    suffix = f" ({', '.join(notes)})" if notes else ""
    return (
        f"- [{ref}] {article.publisher}, {article.date.date().isoformat()}: "
        f"{article.title}{suffix}"
    )


def _update_block(
    update, refs: dict[str, StoryChatArticle], ref_of: dict[str, str], full: bool
) -> str:
    lines = [f"## {update.first_entry_at.date().isoformat()}: {update.headline}"]
    if update.summary:
        lines.append(update.summary)
    update_refs = [ref_of[article_id] for article_id in update.article_ids]
    if full:
        lines.extend(_article_line(ref, refs[ref]) for ref in update_refs)
    else:
        lines.append(f"Articles: {', '.join(update_refs)}")
    return "\n".join(lines)


def build_dossier(
    context: StoryChatContext,
    refs: dict[str, StoryChatArticle],
    budget: int = DOSSIER_BUDGET_CHARS,
) -> str:
    """See the module docstring."""
    header = [f"# Story: {context.title or 'Untitled'}"]
    if context.topics:
        header.append(f"Topics: {', '.join(context.topics)}")
    if context.regions:
        header.append(f"Regions: {', '.join(context.regions)}")
    if context.tldr:
        header.append(f"Where it stands: {context.tldr}")
    ref_of = _ref_of(refs)

    collapsed = 0
    while True:
        blocks = [
            _update_block(update, refs, ref_of, full=i >= collapsed)
            for i, update in enumerate(context.updates)
        ]
        text = "\n\n".join(["\n".join(header), *blocks])
        if len(text) <= budget or collapsed >= len(context.updates):
            return text[:budget]
        collapsed += 1


def clip(text: str, limit: int = ARTICLE_TEXT_CHARS) -> str:
    """`text` cut to `limit` characters, marked when it was cut."""
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + " [...]"


def preselect_articles(
    refs: dict[str, StoryChatArticle], question_embedding: list[float] | None
) -> list[str]:
    """The refs of the articles whose text goes in the prompt. See the
    module docstring."""
    with_text = [ref for ref, article in refs.items() if article.has_text]
    if len(with_text) <= SMALL_STORY_TEXTS:
        return with_text
    if question_embedding is None:
        newest = sorted(with_text, key=lambda ref: refs[ref].date, reverse=True)
        return newest[:PRESELECT_COUNT]

    def similarity(ref: str) -> float:
        embedding = refs[ref].embedding
        if embedding is None:
            return -1.0
        return cosine_similarity(question_embedding, embedding)

    return sorted(with_text, key=similarity, reverse=True)[:PRESELECT_COUNT]


def build_question_prompt(question: str, texts: dict[str, str]) -> str:
    """The prompt for one question: the preselected article texts, each
    under its ref, then the question."""
    parts = [
        f'<article ref="{ref}">\n{text}\n</article>' for ref, text in texts.items()
    ]
    parts.append(f"Question: {question}")
    return "\n\n".join(parts)
