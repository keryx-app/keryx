"""Unit tests for share pages (api/domains/stories/service/share.py): the
preview card and the rendered HTML. Pure; the endpoint's data access is
covered by integration tests."""

from datetime import UTC, datetime

from api.domains.stories.service.pages import StoryPage, StoryPageUpdate
from api.domains.stories.service.share import (
    FALLBACK_TITLE,
    MAX_DESCRIPTION_TEXT,
    MAX_TLDR_DESCRIPTION_TEXT,
    StoryShareCard,
    build_share_card,
    render_share_not_found_page,
    render_story_share_page,
)

DAY = datetime(2026, 12, 1, tzinfo=UTC)
FRONTEND = "https://keryx.example"


def update(id_, headline="A headline", summary=None):
    return StoryPageUpdate(
        id=id_,
        headline=headline,
        summary=summary,
        summary_pending=False,
        first_entry_at=DAY,
        latest_entry_at=DAY,
        articles=[],
    )


def story(*updates, title="Lisbon transit strike", publishers=3, tldr=None):
    return StoryPage(
        id="story-1",
        title=title,
        tldr=tldr,
        update_count=len(updates),
        publisher_count=publishers,
        latest_entry_at=DAY,
        tags=[],
        regions=[],
        updates=list(updates),
    )


def card(title="Lisbon transit strike", description="Unions accept a deal"):
    return StoryShareCard(story_id="story-1", title=title, description=description)


def test_describes_the_newest_update_by_its_summary_with_the_counts():
    result = build_share_card(
        story(
            update("u1", summary="Older summary"),
            update("u2", headline="Unions accept a deal", summary="Metro reopens."),
        )
    )

    assert result == StoryShareCard(
        story_id="story-1",
        title="Lisbon transit strike",
        description="Metro reopens. · 2 updates from 3 sources",
    )


def test_describes_a_story_by_its_tldr_when_it_has_one():
    result = build_share_card(
        story(
            update("u1"),
            update("u2", summary="Metro reopens."),
            update("u3", summary="Unions sign the deal."),
            tldr="Lisbon transit workers struck over pay. A deal has ended it.",
        )
    )

    assert result.description == (
        "Lisbon transit workers struck over pay. A deal has ended it. "
        "· 3 updates from 3 sources"
    )


def test_a_long_tldr_is_cut_later_than_a_summary():
    tldr = "word " * 100

    result = build_share_card(story(update("u1"), tldr=tldr))

    text, _ = result.description.split(" · ")
    assert MAX_DESCRIPTION_TEXT < len(text) <= MAX_TLDR_DESCRIPTION_TEXT
    assert text.endswith("word…")


def test_falls_back_to_the_newest_headline_and_uses_singular_counts():
    result = build_share_card(
        story(update("u1", headline="Strike called"), publishers=1)
    )

    assert result.description == "Strike called · 1 update from 1 source"


def test_a_story_without_updates_gets_a_fallback_title_and_only_counts():
    result = build_share_card(story(title=None, publishers=0))

    assert result.title == FALLBACK_TITLE
    assert result.description == "0 updates from 0 sources"


def test_long_summaries_are_cut_at_a_word_with_an_ellipsis():
    summary = "word " * 100

    result = build_share_card(story(update("u1", summary=summary)))

    text, _ = result.description.split(" · ")
    assert len(text) <= MAX_DESCRIPTION_TEXT
    assert text.endswith("word…")


def test_renders_the_preview_tags_with_absolute_urls():
    html = render_story_share_page(card(), frontend_url=f"{FRONTEND}/")

    assert '<meta property="og:title" content="Lisbon transit strike">' in html
    assert '<meta property="og:description" content="Unions accept a deal">' in html
    assert f'<meta property="og:url" content="{FRONTEND}/s/story-1">' in html
    assert f'<meta property="og:image" content="{FRONTEND}/og-image.png">' in html
    assert '<meta name="twitter:card" content="summary_large_image">' in html


def test_redirects_to_the_story_in_the_app():
    html = render_story_share_page(card(), frontend_url=FRONTEND)

    assert 'window.location.replace("/stories/story-1")' in html
    assert '<a href="/stories/story-1">' in html


def test_puts_the_preview_tags_before_the_redirect_script():
    html = render_story_share_page(card(), frontend_url=FRONTEND)

    assert html.index('property="og:image"') < html.index("<script>")


def test_escapes_story_text():
    html = render_story_share_page(
        card(
            title='"Strike" <script>alert(1)</script>',
            description="Rock & roll's </script> end",
        ),
        frontend_url=FRONTEND,
    )

    assert "<script>alert(1)</script>" not in html
    assert "&#34;Strike&#34; &lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "Rock &amp; roll&#39;s &lt;/script&gt; end" in html


def test_escapes_the_redirect_url_inside_the_script():
    html = render_story_share_page(
        StoryShareCard(story_id="</script><b>", title="t", description="d"),
        frontend_url=FRONTEND,
    )

    script = html[html.index("<script>") : html.index("</script>") + len("</script>")]
    assert "<b>" not in script
    assert "\\u003c/script\\u003e\\u003cb\\u003e" in script


def test_the_not_found_page_links_to_the_app():
    html = render_share_not_found_page()

    assert "This story isn't available" in html
    assert '<a href="/">' in html
