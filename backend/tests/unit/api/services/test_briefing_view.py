"""Unit tests for api/services/briefing_view.py. Pure functions, no
database."""

from datetime import UTC, datetime, timedelta

from api.crud.briefing_articles import RegionChipRow, StoryArticleRow
from api.crud.briefings import BriefingItemRow
from api.crud.story_texts import StoryTextRow
from api.services.briefing_view import assemble_briefing_items
from infrastructure.models.briefing import BriefingTier

NOW = datetime(2026, 11, 12, 9, 0, tzinfo=UTC)


def item(
    candidate_id: str = "story-1",
    merged: list[str] | None = None,
    tier: BriefingTier = BriefingTier.LEAD,
    position: int = 1,
) -> BriefingItemRow:
    return BriefingItemRow(
        candidate_id=candidate_id,
        merged_item_ids=merged or [candidate_id],
        tier=tier,
        position=position,
        affinity=1.0,
        importance=0.8,
        publisher_count=2,
        matched={"tags": ["Politics"], "regions": [], "entities": []},
        why="Matched: Politics (Priority).",
        is_new=True,
    )


def article(
    entry_id: str,
    *,
    item_id: str = "story-1",
    hours_old: float = 1,
    source: str = "BBC",
    paywalled: bool = False,
    headline: str | None = "Update headline",
    tag_id: str = "politics",
    tag_title: str = "Politics",
    title: str | None = None,
) -> StoryArticleRow:
    return StoryArticleRow(
        entry_id=entry_id,
        item_id=item_id,
        title=title or f"Title {entry_id}",
        url=f"https://example.com/{entry_id}",
        date=NOW - timedelta(hours=hours_old),
        source_id=f"src-{source}",
        source_name=source,
        is_paywalled=paywalled,
        headline=headline,
        tag_id=tag_id,
        tag_title=tag_title,
    )


def assemble(items, articles, regions=None, bookmarked=None, since=None, texts=None):
    return assemble_briefing_items(
        items, articles, regions or {}, bookmarked or set(), since, texts or {}
    )


def story_text(
    item_id: str = "story-1",
    headline: str | None = "Generated headline",
    failed: bool = False,
) -> StoryTextRow:
    return StoryTextRow(
        item_id=item_id,
        headline=headline,
        summary="Generated summary." if headline else None,
        generated_at=NOW if headline else None,
        failed_at=NOW if failed else None,
    )


def test_copies_the_stored_fields():
    [view] = assemble([item()], [article("e1")])

    assert view.candidate_id == "story-1"
    assert view.tier == BriefingTier.LEAD
    assert view.position == 1
    assert view.is_new is True
    assert view.why == "Matched: Politics (Priority)."
    assert view.matched.tags == ["Politics"]


def test_headline_is_the_headline_or_the_standalone_article_title():
    [grouped] = assemble([item()], [article("e1", headline="Election")])
    [standalone] = assemble(
        [item(candidate_id="e2")],
        [article("e2", item_id="e2", headline=None, title="Standalone")],
    )

    assert grouped.headline == "Election"
    assert standalone.headline == "Standalone"


def test_articles_are_newest_first_and_publishers_are_capped_at_three():
    articles = [
        article("e1", hours_old=5, source="A"),
        article("e2", hours_old=1, source="B"),
        article("e3", hours_old=2, source="C"),
        article("e4", hours_old=3, source="B"),
        article("e5", hours_old=4, source="D"),
    ]

    [view] = assemble([item()], articles)

    assert [a.entry_id for a in view.articles] == ["e2", "e3", "e4", "e5", "e1"]
    assert view.publishers == ["B", "C", "D"]
    assert view.publisher_count == 4


def test_one_publisher_is_still_counted():
    [view] = assemble([item()], [article("e1")])

    assert view.publishers == ["BBC"]
    assert view.publisher_count == 1


def test_articles_of_every_merged_story_are_included():
    [view] = assemble(
        [item(merged=["story-1", "story-2"])],
        [
            article("e1", item_id="story-1"),
            article("e2", item_id="story-2", source="CNN"),
        ],
    )

    assert {a.entry_id for a in view.articles} == {"e1", "e2"}
    assert view.publisher_count == 2


def test_tags_put_the_representative_first_then_the_rest_by_title():
    [view] = assemble(
        [item(merged=["story-1", "story-2", "story-3"])],
        [
            article("e1", item_id="story-1", tag_id="t-w", tag_title="World"),
            article("e2", item_id="story-2", tag_id="t-e", tag_title="Economy"),
            article("e3", item_id="story-3", tag_id="t-b", tag_title="Business"),
        ],
    )

    assert [t.title for t in view.tags] == ["World", "Business", "Economy"]


def test_regions_are_most_frequent_first_and_capped_at_three():
    greece = RegionChipRow(id="gr", name="Greece")
    france = RegionChipRow(id="fr", name="France")
    italy = RegionChipRow(id="it", name="Italy")
    spain = RegionChipRow(id="es", name="Spain")
    regions = {
        "e1": [greece, spain],
        "e2": [greece, italy],
        "e3": [france],
    }

    [view] = assemble(
        [item()], [article("e1"), article("e2"), article("e3")], regions=regions
    )

    assert [r.name for r in view.regions] == ["Greece", "France", "Italy"]


def test_representative_is_the_newest_free_article_of_the_representative_story():
    [view] = assemble(
        [item(merged=["story-1", "story-2"])],
        [
            article("old-free", item_id="story-1", hours_old=3),
            article("new-paywalled", item_id="story-1", hours_old=1, paywalled=True),
            article("other-story", item_id="story-2", hours_old=0.5),
        ],
        bookmarked={"old-free"},
    )

    assert view.representative_entry_id == "old-free"
    assert view.bookmarked is True
    assert view.is_paywalled is False


def test_an_all_paywalled_item_uses_its_newest_article_and_is_flagged():
    [view] = assemble(
        [item()],
        [
            article("e1", hours_old=3, paywalled=True),
            article("e2", hours_old=1, paywalled=True),
        ],
    )

    assert view.representative_entry_id == "e2"
    assert view.is_paywalled is True
    assert view.bookmarked is False


def test_new_article_count_counts_articles_after_since():
    articles = [article("e1", hours_old=5), article("e2", hours_old=1)]

    [with_since] = assemble([item()], articles, since=NOW - timedelta(hours=2))
    [without] = assemble([item()], articles)

    assert with_since.new_article_count == 1
    assert without.new_article_count is None


def test_an_item_without_articles_is_left_out_and_order_is_kept():
    views = assemble(
        [
            item("gone", position=1),
            item("story-2", position=2),
            item("story-1", position=3),
        ],
        [article("e2", item_id="story-2"), article("e1", item_id="story-1")],
    )

    assert [v.candidate_id for v in views] == ["story-2", "story-1"]


def test_generated_text_replaces_the_title_and_is_not_pending():
    [view] = assemble([item()], [article("e1")], texts={"story-1": story_text()})

    assert view.headline == "Generated headline"
    assert view.summary == "Generated summary."
    assert view.summary_pending is False


def test_a_lead_item_without_a_summary_shows_the_title_and_is_pending():
    texts = {"story-1": story_text(headline=None)}

    [view] = assemble([item()], [article("e1")], texts=texts)

    assert view.headline == "Update headline"
    assert view.summary is None
    assert view.summary_pending is True


def test_a_failed_first_attempt_shows_the_title_and_is_not_pending():
    texts = {"story-1": story_text(headline=None, failed=True)}

    [view] = assemble([item()], [article("e1")], texts=texts)

    assert view.headline == "Update headline"
    assert view.summary is None
    assert view.summary_pending is False


def test_an_also_item_without_text_is_not_pending():
    [view] = assemble([item(tier=BriefingTier.ALSO)], [article("e1")])

    assert view.summary_pending is False


def test_an_also_item_with_existing_text_shows_it_and_is_not_pending():
    [view] = assemble(
        [item(tier=BriefingTier.ALSO)], [article("e1")], texts={"story-1": story_text()}
    )

    assert view.headline == "Generated headline"
    assert view.summary_pending is False


def test_an_item_whose_update_is_gone_shows_the_title_and_is_not_pending():
    [view] = assemble([item()], [article("e1")])

    assert view.headline == "Update headline"
    assert view.summary is None
    assert view.summary_pending is False


# --- story_marker (KER-227) ------------------------------------------------------

from api.crud.stories import StoryOverviewItem, StoryOverviewUpdateItem  # noqa: E402
from api.services.story_markers import MAX_EARLIER_UPDATES, story_marker  # noqa: E402


def overview(*days: int, title: str | None = "Jensen Huang scandal at Nvidia"):
    return StoryOverviewItem(
        story_id="story-x",
        title=title,
        updates=[
            StoryOverviewUpdateItem(
                id=f"u{day}",
                headline=f"Update from day {day}",
                first_entry_at=datetime(2026, 11, day, tzinfo=UTC),
            )
            for day in days
        ],
    )


def test_a_single_update_story_has_no_marker():
    assert story_marker("u20", overview(20)) is None
    assert story_marker("u20", None) is None


def test_the_marker_lists_the_latest_earlier_updates_newest_first():
    marker = story_marker("u27", overview(18, 20, 23, 27))

    assert marker.id == "story-x"
    assert marker.title == "Jensen Huang scandal at Nvidia"
    assert marker.update_count == 4
    assert [u.id for u in marker.earlier_updates] == ["u23", "u20"]
    assert len(marker.earlier_updates) == MAX_EARLIER_UPDATES
    assert marker.earlier_updates[0].date == datetime(2026, 11, 23, tzinfo=UTC)


def test_later_updates_count_but_are_not_listed_as_earlier():
    marker = story_marker("u20", overview(18, 20, 27))

    assert marker.update_count == 3
    assert [u.id for u in marker.earlier_updates] == ["u18"]


def test_an_untitled_story_takes_its_oldest_updates_headline():
    marker = story_marker("u23", overview(20, 23, title=None))

    assert marker.title == "Update from day 20"


def test_an_update_missing_from_its_overview_has_no_marker():
    assert story_marker("gone", overview(20, 23)) is None
