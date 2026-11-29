"""Unit tests for `parse_pub_date` (api/readers/dates.py).

RSS `pubDate` values are RFC-2822-ish strings. Most feeds report an
unambiguous offset (`GMT`, `+0000`, ...), but American sources routinely
label the date with a *named* zone abbreviation such as `EST` -- and keep
writing that same standard-time abbreviation even while their local clock is
actually observing daylight saving (i.e. really `EDT`, one hour further
east/UTC). Both Python's stdlib RFC-2822 parser and Postgres's own
`timestamptz` input treat named abbreviations as a *fixed* offset (`EST` is
always -05:00), so taking the abbreviation at face value silently produces a
timestamp that's off by an hour for the ~8 months a year the US observes DST
-- which is what made recently-published articles render as "in 32 minutes"
instead of "28 minutes ago".
"""

from datetime import UTC, datetime

from api.platform.readers.dates import parse_pub_date


def test_parses_unambiguous_gmt_offset():
    assert parse_pub_date("Mon, 01 Jan 2024 10:00:00 GMT") == datetime(
        2024, 1, 1, 10, 0, 0, tzinfo=UTC
    )


def test_parses_unambiguous_numeric_offset():
    assert parse_pub_date("Mon, 01 Jan 2024 10:00:00 +0200") == datetime(
        2024, 1, 1, 8, 0, 0, tzinfo=UTC
    )


def test_corrects_est_label_to_the_real_dst_aware_offset_in_august():
    """The bug report's exact case: ESPN stamps `EST` in August, when
    America/New_York is actually observing EDT (UTC-04:00), not the
    UTC-05:00 that the literal `EST` abbreviation implies."""
    assert parse_pub_date("Wed, 26 Aug 2026 15:56:44 EST") == datetime(
        2026, 8, 26, 19, 56, 44, tzinfo=UTC
    )


def test_est_label_is_taken_as_is_in_january_when_it_is_actually_correct():
    """In January, America/New_York really is on standard time, so EST's
    usual -05:00 offset is correct and must be preserved."""
    assert parse_pub_date("Mon, 01 Jan 2024 10:00:00 EST") == datetime(
        2024, 1, 1, 15, 0, 0, tzinfo=UTC
    )


def test_corrects_pdt_label_for_pacific_sources():
    assert parse_pub_date("Wed, 26 Aug 2026 08:00:00 PDT") == datetime(
        2026, 8, 26, 15, 0, 0, tzinfo=UTC
    )
