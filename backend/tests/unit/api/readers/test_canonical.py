"""Unit tests for `canonical_id` (api/readers/canonical.py).

The sample URLs are real values captured from the feeds this project
ingests (see backend/scripts/data/news_sources.json). The BBC cases are
the ones that motivate this helper: BBC bumps a `#0`/`#1`/`#2` fragment
on the <guid> and appends `?at_medium=RSS&at_campaign=rss` to the <link>
every time an article is edited, so three "different" links are really
one article.
"""

import pytest

from api.readers.canonical import canonical_id

BBC = "https://bbc.co.uk/sport/football/articles/c70dkgx1yepo"


@pytest.mark.parametrize(
    "link",
    [
        "https://www.bbc.co.uk/sport/football/articles/c70dkgx1yepo?at_medium=RSS&at_campaign=rss",
        "https://www.bbc.co.uk/sport/football/articles/c70dkgx1yepo?at_medium=RSS&at_campaign=rss#0",
        "https://www.bbc.co.uk/sport/football/articles/c70dkgx1yepo?at_medium=RSS&at_campaign=rss#1",
        "https://www.bbc.co.uk/sport/football/articles/c70dkgx1yepo#2",
        "https://www.bbc.co.uk/sport/football/articles/c70dkgx1yepo/",
        "HTTPS://WWW.BBC.CO.UK/sport/football/articles/c70dkgx1yepo",
    ],
)
def test_bbc_variants_all_collapse_to_one_key(link):
    assert canonical_id(link) == BBC


def test_strips_utm_params_but_keeps_meaningful_query():
    link = "https://example.com/story?id=42&utm_source=rss&utm_medium=feed"
    assert canonical_id(link) == "https://example.com/story?id=42"


def test_stable_espn_link_is_unchanged_apart_from_www():
    link = "https://www.espn.com/soccer/story/_/id/49746632/live-transfer-window"
    assert (
        canonical_id(link)
        == "https://espn.com/soccer/story/_/id/49746632/live-transfer-window"
    )


def test_guardian_dated_permalink_is_unchanged_apart_from_www():
    link = "https://www.theguardian.com/world/2026/aug/31/morocco-ceuta-border-breach"
    assert (
        canonical_id(link)
        == "https://theguardian.com/world/2026/aug/31/morocco-ceuta-border-breach"
    )


def test_techcrunch_trailing_slash_removed():
    link = (
        "https://techcrunch.com/2026/09/01/who-is-john-ternus-the-incoming-apple-ceo/"
    )
    assert (
        canonical_id(link)
        == "https://techcrunch.com/2026/09/01/who-is-john-ternus-the-incoming-apple-ceo"
    )


def test_non_url_value_returned_stripped():
    assert canonical_id("  US-EN-49746632 ") == "US-EN-49746632"


def test_empty_input_returns_empty():
    # `insert_news_entries` never passes an empty link -- the RSS parser
    # requires <link> -- but the helper must still never raise.
    assert canonical_id("") == ""
