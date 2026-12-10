import pytest

from paper_deadlines.official import cc_moment
from paper_deadlines.timeutil import date_range, from_utc, localize, zone


@pytest.mark.parametrize('tz, expected', [
    ('AoE', '2026-11-17T19:59:59+08:00'),
    ('UTC-12', '2026-11-17T19:59:59+08:00'),
    ('UTC-8', '2026-11-17T15:59:59+08:00'),
    ('PST', '2026-11-17T15:59:59+08:00'),
    ('GMT', '2026-11-17T07:59:59+08:00'),
    ('UTC+8', '2026-11-16T23:59:59+08:00'),
    ('America/Los_Angeles', '2026-11-17T15:59:59+08:00'),
])
def test_published_zones_convert_to_beijing(tz, expected):
    assert localize('2026-11-16', '23:59:59', tz) == expected


def test_unknown_zone_is_not_guessed():
    assert zone('CST') is None
    assert localize('2026-11-16', '23:59', 'somewhere') is None


def test_daylight_saving_follows_the_named_zone():
    assert localize('2027-05-04', '23:59', 'America/Los_Angeles') == '2027-05-05T14:59:00+08:00'


def test_cc_cells_prefer_the_exact_countdown_timestamp():
    assert cc_moment("Nov 16 '26 (Anywhere on Earth)", '2026/11/17 11:59:59') == ('2026-11-17T19:59:59+08:00', None)
    assert cc_moment("Jan 14 '27 (Anywhere on Earth)") == ('2027-01-15T19:59:59+08:00', '2027-01-14')
    assert cc_moment("Feb 26 '26 10:00 PM UTC") == ('2026-02-27T06:00:00+08:00', '2026-02-26')
    assert cc_moment("Nov 05 '26") == (None, '2026-11-05')
    assert cc_moment('Date (America/Los_Angeles)') == (None, None)
    assert from_utc('2026/11/17 11:59:59') == '2026-11-17T19:59:59+08:00'


@pytest.mark.parametrize('text, expected', [
    ('June 22-24, 2027', ('2027-06-22', '2027-06-24')),
    ('April 29 - May 4, 2027', ('2027-04-29', '2027-05-04')),
    ('Oct 5-7', ('2027-10-05', '2027-10-07')),
    ('September 10 - 12', ('2027-09-10', '2027-09-12')),
    ('TBA', (None, None)),
])
def test_conference_date_ranges(text, expected):
    assert date_range(text, 2027) == expected
