"""Unit tests for the story page rules (api/domains/stories/service/pages.py). Pure
assembly; the endpoint's data access is covered by integration tests."""

from datetime import UTC, datetime, timedelta

from api.domains.stories.service.pages import assemble_story_page
from api.domains.stories.types import (
    StoryPageArticleItem,
    StoryPageItem,
    StoryPageUpdateItem,
)

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


def article(id_, title="An article", hours_ago=1):
    return StoryPageArticleItem(
        id=id_,
        title=title,
        url=f"https://example.com/{id_}",
        date=NOW - timedelta(hours=hours_ago),
        publisher="Reuters",
        is_paywalled=False,
    )


def update(
    id_,
    *,
    headline=None,
    summary=None,
    failed_minutes_ago=None,
    day=20,
    tag=("politics", "Politics"),
    publisher="Reuters",
):
    return StoryPageUpdateItem(
        id=id_,
        tag_id=tag[0],
        tag_title=tag[1],
        headline=headline,
        summary=summary,
        summary_generated_at=NOW if summary else None,
        summary_failed_at=(
            NOW - timedelta(minutes=failed_minutes_ago)
            if failed_minutes_ago is not None
            else None
        ),
        first_entry_at=datetime(2026, 11, day, tzinfo=UTC),
        latest_entry_at=datetime(2026, 11, day, 6, tzinfo=UTC),
        articles=[
            article(f"{id_}-a", title=f"Newest article of {id_}").model_copy(
                update={
                    "publisher": publisher,
                    "date": datetime(2026, 11, day, 6, tzinfo=UTC),
                }
            )
        ],
    )


def page(*updates, title="Lisbon transit strike", tldr=None):
    return StoryPageItem(id="story-1", title=title, tldr=tldr, updates=list(updates))


def test_updates_keep_their_order_and_fall_back_to_their_article_title():
    story, _ = assemble_story_page(
        page(update("u1", headline="Strike announced"), update("u2", day=22)),
        bookmarked=set(),
        now=NOW,
    )

    assert story.title == "Lisbon transit strike"
    assert story.update_count == 2
    assert [u.headline for u in story.updates] == [
        "Strike announced",
        "Newest article of u2",
    ]


def test_an_untitled_story_takes_its_oldest_updates_headline():
    story, _ = assemble_story_page(
        page(update("u1", headline="Strike announced"), title=None), set(), NOW
    )

    assert story.title == "Strike announced"


def test_updates_without_a_summary_are_pending_and_requested():
    story, pending = assemble_story_page(
        page(
            update("written", summary="Done."),
            update("missing"),
            update("failed", failed_minutes_ago=5),
            update("retry", failed_minutes_ago=90),
        ),
        set(),
        NOW,
    )

    flags = {u.id: (u.summary, u.summary_pending) for u in story.updates}
    assert flags == {
        "written": ("Done.", False),
        "missing": (None, True),
        "failed": (None, False),
        "retry": (None, True),
    }
    assert pending == ["missing", "retry"]


def test_articles_carry_the_readers_bookmarks():
    story, _ = assemble_story_page(page(update("u1")), {"u1-a"}, NOW)

    [only] = story.updates[0].articles
    assert only.bookmarked is True
    assert only.publisher == "Reuters"


def test_the_header_sums_up_topics_regions_publishers_and_the_latest_article():
    from api.domains.stories.types import RegionChipRow

    lisbon = RegionChipRow(id="lisbon", name="Lisbon")
    portugal = RegionChipRow(id="portugal", name="Portugal")
    story, _ = assemble_story_page(
        page(
            update("u1", day=20, tag=("politics", "Politics"), publisher="Reuters"),
            update("u2", day=22, tag=("economy", "Economy"), publisher="AP"),
            update("u3", day=25, tag=("politics", "Politics"), publisher="Reuters"),
        ),
        set(),
        NOW,
        {"u1-a": [portugal], "u2-a": [lisbon, portugal], "u3-a": [lisbon]},
    )

    assert [(t.id, t.name) for t in story.tags] == [
        ("politics", "Politics"),
        ("economy", "Economy"),
    ]
    # Lisbon and Portugal both appear twice: ties go by name.
    assert [r.name for r in story.regions] == ["Lisbon", "Portugal"]
    assert story.publisher_count == 2
    assert story.latest_entry_at == datetime(2026, 11, 25, 6, tzinfo=UTC)


def test_the_page_says_whether_the_reader_saved_the_story():
    saved, _ = assemble_story_page(
        page(update("u1")), set(), NOW, story_bookmarked=True
    )
    unsaved, _ = assemble_story_page(page(update("u1")), set(), NOW)

    assert (saved.bookmarked, unsaved.bookmarked) == (True, False)


def test_updates_say_whether_they_are_breaking():
    story, _ = assemble_story_page(
        page(update("u1"), update("u2")), set(), NOW, breaking_update_ids={"u2"}
    )

    assert [u.is_breaking for u in story.updates] == [False, True]


def test_the_page_carries_the_story_tldr():
    story, _ = assemble_story_page(
        page(update("u1"), tldr="Workers struck. Talks resume."), set(), NOW
    )

    assert story.tldr == "Workers struck. Talks resume."


def test_a_story_without_a_tldr_has_none():
    story, _ = assemble_story_page(page(update("u1")), set(), NOW)

    assert story.tldr is None
