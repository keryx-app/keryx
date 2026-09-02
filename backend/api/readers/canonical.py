"""Derive a stable per-article identity from a feed item's <link>.

Feeds routinely vary the parts of a URL that do not identify the article.
BBC increments a `#0`/`#1`/`#2` fragment on the <guid> and appends
`?at_medium=RSS&at_campaign=rss` tracking params to the <link> every time
an article is edited, so the same story arrives as several "new" URLs.
`canonical_id` reduces a link to the parts that actually identify the
article, so those variants dedupe to a single `news_entries` row.

This is the single source of truth for article identity. The Alembic
backfill migration keeps a *frozen copy* of this logic rather than
importing it (migrations must not depend on app code that can change
after they have run).
"""

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

_TRACKING_PARAM_PREFIXES = ("utm_",)
_TRACKING_PARAM_NAMES = frozenset(
    {
        "at_medium",
        "at_campaign",
        "at_custom1",
        "at_custom2",
        "at_custom3",
        "at_custom4",
        "cmp",
        "ns_campaign",
        "ns_mchannel",
        "ns_source",
        "fbclid",
        "gclid",
    }
)


def _is_tracking_param(name: str) -> bool:
    lowered = name.lower()
    return lowered in _TRACKING_PARAM_NAMES or lowered.startswith(
        _TRACKING_PARAM_PREFIXES
    )


def canonical_id(link: str) -> str:
    """Return `link` reduced to the parts that identify the article.

    Drops the URL fragment, drops tracking query params, lowercases the
    scheme and host, strips a leading `www.`, and strips a trailing `/`
    from the path. A value that is not a URL (no scheme or no host) is
    returned stripped of surrounding whitespace. Only returns `""` if
    given `""`.
    """
    stripped = link.strip()
    parts = urlsplit(stripped)
    if not parts.scheme or not parts.netloc:
        return stripped

    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[len("www.") :]

    kept_query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not _is_tracking_param(key)
    ]

    return urlunsplit(
        (
            parts.scheme.lower(),
            host,
            parts.path.rstrip("/"),
            urlencode(kept_query),
            "",
        )
    )
