"""Catalog sources: the official CCF directory and the aideadlines.org conference list."""
import html
import re

import httpx

from .catalog import CCF_ALIASES, JOURNALS
from .config import SUBS
from .milestones import make, slug
from .timeutil import localize

CCF_BASE = 'https://www.ccf.org.cn/Academic_Evaluation/'
CCF_PAGES = ('ARCH_DCP_SS', 'CN', 'NIS', 'TCSE_SS_PDL', 'DM_CS', 'CGAndMT', 'AI', 'HCIAndPC', 'TCS',
             'Cross_Compre_Emerging')
# The HTTPS endpoint of aideadlines.org fails the TLS handshake for many clients; the page is static.
AIDEADLINES = 'http://aideadlines.org/'
HEADERS = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
                         '(KHTML, like Gecko) Chrome/131.0 Safari/537.36',
           'Accept-Language': 'en-US,en;q=0.9,zh-CN;q=0.8'}


def client(timeout=30):
    return httpx.Client(headers=HEADERS, follow_redirects=True, timeout=timeout)


def clean(text):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', text or ''))).strip()


CCF_TOKEN = re.compile(r'<h4[^>]*>(.*?)</h4>|<h3[^>]*class="m-tit1"[^>]*>\s*([ABC])类\s*</h3>'
                       r'|<li>\s*<div[^>]*>\s*\d+\s*</div>(.*?)</li>', re.S)


def parse_ccf(page):
    rows, kind, rank, category = [], None, None, ''
    for m in CCF_TOKEN.finditer(page):
        if m.group(1) is not None:
            heading = clean(m.group(1))
            if '会议' in heading: kind, rank = 'conference', None
            elif '刊物' in heading or '期刊' in heading: kind, rank = 'journal', None
            elif heading.startswith('('): category = heading.strip('()● ').strip()
        elif m.group(2):
            rank = m.group(2)
        elif kind and rank:
            cells = [clean(c) for c in re.findall(r'<div[^>]*>(.*?)</div>', m.group(3), re.S)]
            if len(cells) >= 4:
                rows.append({'abbr': cells[0], 'name': cells[1], 'publisher': cells[2], 'dblp': cells[3],
                             'rank': rank, 'kind': kind, 'category': category})
    return rows


def fetch_ccf(c):
    rows = []
    for page in CCF_PAGES:
        r = c.get(CCF_BASE + page + '/')
        r.raise_for_status()
        rows += parse_ccf(r.text)
    if not rows: raise RuntimeError('CCF 目录页面结构已变化，未解析到任何条目')
    return rows


ITEM = re.compile(r'<div id="([\w-]+)" class="ConfItem[^"]*">')
DEADLINE_JS = re.compile(r'var timezone = "([^"]*)"\s*;\s*var confDate = moment\.tz\("([^"]+)",\s*timezone\);'
                         r'.*?\$\(\'#([\w-]+) \.timer\'\)', re.S)


def first(pattern, text):
    m = re.search(pattern, text, re.S)
    return clean(m.group(1)).rstrip('.').strip() if m else ''


def parse_aideadlines(page):
    deadlines = {m.group(3): (m.group(2), m.group(1)) for m in DEADLINE_JS.finditer(page)}
    starts = list(ITEM.finditer(page))
    out = []
    for i, m in enumerate(starts):
        body = page[m.end():starts[i + 1].start() if i + 1 < len(starts) else m.end() + 8000]
        subs = [s for s in dict.fromkeys(re.findall(r'data-sub="(\w+)"', body)) if s in SUBS]
        title = re.match(r'(.+?)\s+(\d{4})$', first(r'class="conf-title">\s*<a[^>]*>(.*?)</a>', body))
        if not subs or not title: continue
        deadline, tz = deadlines.get(m.group(1), (None, None))
        out.append({'id': m.group(1), 'name': title.group(1), 'year': int(title.group(2)), 'subs': subs,
                    'link': html.unescape(first(r'<a title="Conference Website" href="([^"]+)"', body)),
                    'full_name': first(r'<div class="desc">(.*?)</div>', body),
                    'date': first(r'<span class="conf-date">(.*?)</span>', body),
                    'place': first(r'<span class="conf-place">(.*?)</span>', body),
                    'note': first(r'<div class="note">(.*?)</div>', body).removeprefix('Note:').strip(),
                    'deadline': deadline, 'timezone': tz})
    if not out: raise RuntimeError('aideadlines 页面结构已变化，未解析到任何会议')
    return out


def fetch_aideadlines(c):
    r = c.get(AIDEADLINES)
    r.raise_for_status()
    return parse_aideadlines(r.text)


def norm(text):
    return re.sub(r'[^a-z0-9]', '', (text or '').lower())


def ccf_lookup(rows):
    """Match by full name before abbreviation: abbreviations such as CL repeat across categories."""
    index = {}
    for r in rows:
        for key in (norm(r['abbr']), norm(r['name'])):
            if key: index.setdefault((r['kind'], key), r)
    return lambda kind, *names: next((index[(kind, norm(n))] for n in names if (kind, norm(n)) in index), None)


def ccf_badge(row):
    return {'rank': row['rank'], 'category': row['category'], 'name': row['name']} if row else None


NOTE_ABSTRACT = re.compile(r'abstract (?:\w+ )?deadline (?:is |on )?(\d{4}-\d{2}-\d{2})(?: (\d{2}:\d{2}(?::\d{2})?))?'
                           r'\s*(AoE|UTC[+-]?\d*|GMT[+-]?\d*)?', re.I)


def baseline(entries):
    """Milestones aideadlines.org gives for one edition (a deadline per entry plus noted abstract deadlines)."""
    out = []
    for i, e in enumerate(entries):
        if e['deadline'] and e['timezone']:
            day, clock = e['deadline'].split(' ')
            at = localize(day, clock, e['timezone'])
            if at:
                label = 'Paper deadline' if i == 0 else 'Deadline · ' + (e['note'][:60] or e['id'])
                out.append(make(label, at=at, original=f'{e["deadline"]} {e["timezone"]}', source='aideadlines',
                                kind_='paper' if i == 0 else 'other'))
        m = NOTE_ABSTRACT.search(e['note'])
        if m and m.group(2) and (m.group(3) or e['timezone']):
            at = localize(m.group(1), m.group(2), m.group(3) or e['timezone'])
            if at: out.append(make('Abstract deadline', at=at, original=m.group(0), source='aideadlines'))
    return out


def build_catalog(ccf_rows, conferences, custom_venues=None):
    lookup = ccf_lookup(ccf_rows)
    venues = {}
    for e in conferences:
        vid = slug(e['name'])
        v = venues.setdefault(vid, {'id': vid, 'kind': 'conference', 'abbr': e['name'], 'name': '', 'subs': [],
                                    'editions': {}})
        v['name'] = e['full_name'] or v['name']
        v['subs'] = list(dict.fromkeys(v['subs'] + e['subs']))
        v['editions'].setdefault(str(e['year']), []).append(e)
    for v in venues.values():
        v['ccf'] = ccf_badge(lookup('conference', v['name'], CCF_ALIASES.get(v['abbr'], v['abbr'])))
    for j in JOURNALS:
        vid = slug(j['abbr'])
        venues[vid] = {**j, 'id': vid, 'kind': 'journal', 'ccf': ccf_badge(lookup('journal', j['name'], j['abbr']))}
    for cv in (custom_venues or []):
        vid = cv['id']
        badge = ccf_badge(lookup(cv['kind'], cv.get('name') or cv['abbr'], CCF_ALIASES.get(cv['abbr'], cv['abbr'])))
        if vid in venues:
            base = venues[vid]
            base['subs'] = list(dict.fromkeys(base.get('subs', []) + cv.get('subs', [])))
            if cv['kind'] == 'conference':
                for yr, entries in (cv.get('editions') or {}).items():
                    base.setdefault('editions', {}).setdefault(yr, entries)
            else:
                base['links'] = {**base.get('links', {}), **(cv.get('links') or {})}
        else:
            venues[vid] = {**cv, 'custom': True, 'ccf': badge}
    return list(venues.values())
