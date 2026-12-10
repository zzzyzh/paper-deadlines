"""Parse the time zones venues publish and convert moments to Beijing time."""
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .config import BEIJING

ABBR = {'AOE': -12, 'UTC': 0, 'GMT': 0, 'Z': 0, 'PT': -8, 'PST': -8, 'PDT': -7, 'MST': -7, 'MDT': -6,
        'ET': -5, 'EST': -5, 'EDT': -4, 'WET': 0, 'WEST': 1, 'BST': 1, 'CET': 1, 'CEST': 2, 'EET': 2,
        'EEST': 3, 'IST': 5.5, 'SGT': 8, 'HKT': 8, 'JST': 9, 'KST': 9, 'AEST': 10, 'AEDT': 11,
        'NZST': 12, 'NZDT': 13}
MONTHS = r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?'
RANGE = re.compile(MONTHS + r'\s+(\d{1,2})(?:st|nd|rd|th)?\s*(?:-|–|—|to|through)\s*(?:' + MONTHS
                   + r'\s+)?(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?', re.I)
SINGLE = re.compile(MONTHS + r'\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?', re.I)


def zone(name):
    text = (name or '').strip()
    key = re.sub(r'[\s()]', '', text).upper().replace('−', '-')
    if key in ('AOE', 'ANYWHEREONEARTH'): key = 'AOE'
    m = re.fullmatch(r'(?:UTC|GMT)([+-])(\d{1,2})(?::?(\d{2}))?', key)
    if m:
        hours = int(m.group(2)) + int(m.group(3) or 0) / 60
        return timezone(timedelta(hours=-hours if m.group(1) == '-' else hours))
    if key in ABBR: return timezone(timedelta(hours=ABBR[key]))
    try:
        return ZoneInfo(text) if '/' in text else None
    except (ValueError, KeyError):
        return None


def beijing(moment):
    return moment.astimezone(BEIJING).isoformat(timespec='seconds')


def localize(day, clock, tz_name):
    """Beijing ISO time for a wall-clock time in a published zone, or None if the zone is unknown."""
    tz = zone(tz_name)
    if tz is None: return None
    parts = [int(x) for x in clock.split(':')]
    moment = datetime.fromisoformat(day).replace(hour=parts[0], minute=parts[1],
                                                 second=parts[2] if len(parts) > 2 else 0, tzinfo=tz)
    return beijing(moment)


def from_utc(stamp, fmt='%Y/%m/%d %H:%M:%S'):
    return beijing(datetime.strptime(stamp, fmt).replace(tzinfo=timezone.utc))


def month_number(name):
    return datetime.strptime(name[:3].title(), '%b').month


def date_range(text, year):
    """Best-effort (start, end) ISO dates from strings such as 'June 22-24, 2027' or 'April 29 - May 4'."""
    m = RANGE.search(text or '')
    if m:
        y = int(m.group(5) or year)
        start = date(y, month_number(m.group(1)), int(m.group(2)))
        end = date(y, month_number(m.group(3) or m.group(1)), int(m.group(4)))
        return start.isoformat(), end.isoformat()
    m = SINGLE.search(text or '')
    if m:
        d = date(int(m.group(3) or year), month_number(m.group(1)), int(m.group(2))).isoformat()
        return d, d
    return None, None
