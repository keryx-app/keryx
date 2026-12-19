"""Unit tests for api/domains/chat/rules/dossier.py."""

from api.domains.chat.rules.dossier import (
    SMALL_STORY_TEXTS,
    article_refs,
    build_dossier,
    build_question_prompt,
    clip,
    preselect_articles,
)
from tests.unit.api.domains.chat.factories import article, context


def test_refs_follow_the_story_order():
    story = context(
        [("Talks stall", [article("x"), article("y")]), ("Deal", [article("z")])]
    )

    refs = article_refs(story)

    assert {ref: a.id for ref, a in refs.items()} == {"a1": "x", "a2": "y", "a3": "z"}


def test_dossier_holds_the_story_updates_and_article_lines():
    story = context(
        [
            ("Talks stall", [article("x", day=10, publisher="Politico")]),
            ("Deal agreed", [article("y", day=18, paywalled=True, has_text=False)]),
        ]
    )

    dossier = build_dossier(story, article_refs(story))

    assert dossier.startswith("# Story: Gas price cap")
    assert "Topics: Energy" in dossier
    assert "Regions: European Union" in dossier
    assert "Where it stands: Ministers agreed a cap." in dossier
    assert "## 2026-12-10: Talks stall\nSummary of Talks stall." in dossier
    assert "- [a1] Politico, 2026-12-10: Title of x" in dossier
    assert (
        "- [a2] Reuters, 2026-12-18: Title of y (paywalled, headline only)" in dossier
    )
    assert dossier.index("Talks stall") < dossier.index("Deal agreed")


def test_dossier_without_title_or_tldr():
    story = context([("Floods", [article("x")])], title=None, tldr=None)

    dossier = build_dossier(story, article_refs(story))

    assert dossier.startswith("# Story: Untitled")
    assert "Where it stands" not in dossier


def test_over_budget_the_oldest_updates_list_refs_only():
    story = context(
        [
            ("Oldest", [article(f"o{i}", day=1) for i in range(3)]),
            ("Newest", [article(f"n{i}", day=18) for i in range(3)]),
        ]
    )
    refs = article_refs(story)
    full = build_dossier(story, refs)

    dossier = build_dossier(story, refs, budget=len(full) - 1)

    assert "Articles: a1, a2, a3" in dossier
    assert "- [a1]" not in dossier
    assert "- [a4] Reuters" in dossier
    assert len(dossier) < len(full)


def test_a_dossier_that_never_fits_is_cut_to_the_budget():
    story = context([("Only", [article("x")])])

    assert len(build_dossier(story, article_refs(story), budget=20)) == 20


def test_clip_marks_cut_text():
    assert clip("short", limit=10) == "short"
    assert clip("a long article text", limit=6) == "a long [...]"


def test_a_small_story_sends_every_text():
    articles = [article(f"x{i}") for i in range(SMALL_STORY_TEXTS)]
    articles.append(article("no-text", has_text=False))
    refs = article_refs(context([("All", articles)]))

    picked = preselect_articles(refs, question_embedding=None)

    assert picked == [f"a{i}" for i in range(1, SMALL_STORY_TEXTS + 1)]


def test_a_big_story_sends_the_three_closest_to_the_question():
    articles = [article(f"far{i}", embedding=[0.0, 1.0]) for i in range(5)]
    articles += [
        article("close", embedding=[1.0, 0.1]),
        article("closest", embedding=[1.0, 0.0]),
        article("near", embedding=[1.0, 0.5]),
        article("unembedded", embedding=None),
    ]
    refs = article_refs(context([("Big", articles)]))

    picked = preselect_articles(refs, question_embedding=[1.0, 0.0])

    assert [refs[ref].id for ref in picked] == ["closest", "close", "near"]


def test_without_a_question_embedding_the_newest_three_go_in():
    articles = [article(f"d{day}", day=day) for day in range(1, 9)]
    refs = article_refs(context([("Big", articles)]))

    picked = preselect_articles(refs, question_embedding=None)

    assert [refs[ref].id for ref in picked] == ["d8", "d7", "d6"]


def test_question_prompt_puts_the_texts_before_the_question():
    prompt = build_question_prompt("Why?", {"a2": "Text two.", "a5": "Text five."})

    assert prompt == (
        '<article ref="a2">\nText two.\n</article>\n\n'
        '<article ref="a5">\nText five.\n</article>\n\n'
        "Question: Why?"
    )
