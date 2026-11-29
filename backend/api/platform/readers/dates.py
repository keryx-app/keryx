"""Parsing for RSS `pubDate` values, normalized to UTC.

`pubDate` is RFC-2822-ish. Most feeds report an unambiguous offset (`GMT`,
`+0000`, ...), which the stdlib parses correctly. American sources, however,
routinely label the date with a *named* zone abbreviation such as `EST` --
and keep writing that same standard-time abbreviation even while their local
clock is actually observing daylight saving (i.e. it's really `EDT`, one
hour further from UTC). Both Python's `email.utils.parsedate_to_datetime`
and Postgres's own `timestamptz` input treat named abbreviations as a
*fixed* offset (`EST` is always -05:00), so taking the abbreviation at face
value silently produces a timestamp that's off by an hour for the ~8 months
a year the US observes DST -- e.g. a genuinely 28-minutes-old article
rendering as "in 32 minutes".

`parse_pub_date` re-resolves those ambiguous abbreviations against their
real IANA zone (which knows the correct DST-aware offset for the given
date), rather than trusting the specific letter the source wrote.
"""

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

# RFC 2822 permits (and these US feeds emit) a named zone abbreviation
# instead of a numeric offset. Map the ones that are ambiguous between
# standard and daylight time to the real IANA zone they're meant to
# abbreviate.
_AMBIGUOUS_ZONE_ABBREVIATIONS = {
    "EST": "America/New_York",
    "EDT": "America/New_York",
    "CST": "America/Chicago",
    "CDT": "America/Chicago",
    "MST": "America/Denver",
    "MDT": "America/Denver",
    "PST": "America/Los_Angeles",
    "PDT": "America/Los_Angeles",
}


def parse_pub_date(raw: str) -> datetime:
    """Parse an RFC-2822-style `pubDate` into a UTC-aware `datetime`.

    Raises `ValueError` if `raw` isn't a parseable date, same as the stdlib
    parser it wraps -- callers should treat that the same as any other
    malformed-item condition.
    """
    parsed = parsedate_to_datetime(raw)

    zone_name = _AMBIGUOUS_ZONE_ABBREVIATIONS.get(raw.strip().rsplit(" ", 1)[-1])
    if zone_name is not None:
        # `parsed`'s wall-clock fields are correct regardless of what offset
        # the parser assigned to the abbreviation -- only the offset itself
        # is potentially wrong. Re-attach the real zone and let it compute
        # the DST-aware offset for this specific date instead.
        parsed = parsed.replace(tzinfo=ZoneInfo(zone_name))

    return parsed.astimezone(UTC)
