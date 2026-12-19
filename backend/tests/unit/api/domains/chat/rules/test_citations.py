"""Unit tests for api/domains/chat/rules/citations.py."""

from api.domains.chat.rules.citations import parse_citations
from api.domains.chat.rules.dossier import article_refs
from tests.unit.api.domains.chat.factories import article, context

REFS = article_refs(
    context(
        [("Deal", [article("x", publisher="Reuters"), article("y", publisher="FT")])]
    )
)


def test_maps_markers_to_articles_in_order_of_first_appearance():
    citations, dropped = parse_citations(
        "Cap agreed [a2]. Germany objected [a1][a2].", REFS
    )

    assert [(c.ref, c.article_id, c.publisher) for c in citations] == [
        ("a2", "y", "FT"),
        ("a1", "x", "Reuters"),
    ]
    assert citations[0].url == "https://example.com/y"
    assert dropped == 0


def test_reads_several_refs_in_one_marker():
    citations, dropped = parse_citations("Both said so [a1, a2].", REFS)

    assert [c.ref for c in citations] == ["a1", "a2"]
    assert dropped == 0


def test_drops_and_counts_refs_that_name_no_article():
    citations, dropped = parse_citations(
        "Made up [a9]. Real [a1]. Also [a1, a7].", REFS
    )

    assert [c.ref for c in citations] == ["a1"]
    assert dropped == 2


def test_an_answer_without_markers_has_no_citations():
    assert parse_citations("Our coverage doesn't say.", REFS) == ([], 0)
