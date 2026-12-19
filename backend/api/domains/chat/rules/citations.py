"""Citations in a story chat answer (KER-304).

The model cites articles as `[a3]`, or several at once as `[a1, a3]`. Each
known ref becomes one citation, in order of first appearance. A ref that
names no article in the story is dropped and counted, so made-up citations
show in the log.
"""

import re

from api.domains.chat.types import ChatCitation
from api.domains.stories.types import StoryChatArticle

_MARKER = re.compile(r"\[(a\d+(?:\s*,\s*a\d+)*)\]")


def parse_citations(
    answer: str, refs: dict[str, StoryChatArticle]
) -> tuple[list[ChatCitation], int]:
    """The answer's citations, and how many markers were dropped."""
    citations: dict[str, ChatCitation] = {}
    dropped = 0
    for marker in _MARKER.finditer(answer):
        for ref in (part.strip() for part in marker.group(1).split(",")):
            article = refs.get(ref)
            if article is None:
                dropped += 1
            elif ref not in citations:
                citations[ref] = ChatCitation(
                    ref=ref,
                    article_id=article.id,
                    publisher=article.publisher,
                    title=article.title,
                    url=article.url,
                )
    return list(citations.values()), dropped
